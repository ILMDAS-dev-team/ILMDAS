"""Payment record workflows (ILMDAS-66).

``create_payment`` stores a pending payment with an explicit amount and currency.
``update_status`` moves it to a final status once, keeping the same local reference
and adding the provider's reference. ``start_payment`` lets a member pay for an
enabled service through the approved provider (ILMDAS-63). Provider adapters and callbacks (ILMDAS-63 to 65)
and the manual bank-transfer review (ILMDAS-525) go through these two functions.
"""

from __future__ import annotations

import logging
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.models import record_audit_event
from apps.core.exceptions import Conflict
from apps.core.redaction import find_card_number, mask_card_numbers

from . import chargeable
from .models import Payment
from .providers import ProviderUnavailable, get_provider
from .providers.disabled import NOT_APPROVED_MESSAGE

logger = logging.getLogger("ilmdas.payments")


def _audit(action: str, actor: Any, payment: Payment, request: Any) -> None:
    record_audit_event(
        action,
        actor=actor,
        object_type="payment",
        object_id=str(payment.pk),
        # Status and references only (ILMDAS-67): amounts and payer details stay on
        # the payment row, and nothing card-related exists to log.
        details={
            "local_reference": payment.local_reference,
            "provider_reference": payment.provider_reference,
            "status": payment.status,
        },
        request=request,
        # Provider callbacks run without a signed-in user; the given actor is used then.
        actor_from_request=actor is None,
    )


def create_payment(
    *,
    user: Any,
    purpose: str,
    purpose_id: int,
    amount: Decimal | str,
    currency: str | None,
    provider: str,
    channel: str = "",
    actor: Any = None,
    request: Any = None,
) -> Payment:
    """Store a pending payment. The currency must be given: none is assumed."""
    errors: dict[str, list[str]] = {}
    if not currency:
        errors["currency"] = ["The currency is required."]
    try:
        amount = Decimal(str(amount))
    except (InvalidOperation, ValueError):
        errors["amount"] = ["Enter a valid amount."]
    if errors or not currency:
        raise ValidationError(errors)

    payment = Payment(
        user=user,
        purpose=purpose,
        purpose_id=purpose_id,
        amount=amount,
        currency=currency,
        provider=provider,
        channel=channel,
    )
    payment.full_clean()
    payment.save()
    _audit("payment.created", actor, payment, request)
    return payment


def update_status(
    payment: Payment,
    *,
    status: str,
    provider_reference: str = "",
    channel: str = "",
    actor: Any = None,
    request: Any = None,
) -> Payment:
    """Move a pending payment to a final status, once.

    The local reference never changes. The provider reference and channel are added
    when given; a card number inside the reference is masked, not stored (ILMDAS-67). Repeating the same final status (e.g. a duplicate callback) changes
    nothing; any other change to a final payment is refused.
    """
    if status not in Payment.FINAL_STATUSES:
        choices = ", ".join(Payment.FINAL_STATUSES)
        raise ValidationError({"status": [f"Use one of: {choices}."]})
    if channel and channel not in Payment.Channel.values:
        raise ValidationError({"channel": ["Unknown payment channel."]})
    if find_card_number(provider_reference, strict=True):
        # Never store a card number, but never leave a paid payment pending over a
        # reference that only looks like one either: keep it with the digits masked.
        logger.warning("Masked a card-like provider reference on payment %s", payment.pk)
        provider_reference = mask_card_numbers(provider_reference)

    with transaction.atomic():
        locked = Payment.objects.select_for_update().get(pk=payment.pk)
        if (
            locked.provider_reference
            and provider_reference
            and (provider_reference != locked.provider_reference)
        ):
            raise Conflict("This payment already has a different provider reference.")
        if locked.is_final:
            if locked.status == status:
                return locked
            raise Conflict("This payment is already final.")

        locked.status = status
        locked.completed_at = timezone.now()
        if provider_reference:
            locked.provider_reference = provider_reference
        if channel:
            locked.channel = channel
        locked.save(
            update_fields=[
                "status",
                "completed_at",
                "provider_reference",
                "channel",
                "updated_at",
            ]
        )
    _audit(f"payment.{status}", actor, locked, request)
    return locked


SERVICE_NOT_ENABLED_MESSAGE = (
    "Online payment is not enabled for this service yet. Please pay at the library."
)


def start_payment(
    *, user: Any, service: str, object_id: int, request: Any = None
) -> tuple[Payment, bool]:
    """Start (or resume) an online payment for one item of an enabled service.

    Returns the payment, with its ``checkout_url``, and whether it was created now.
    Nothing is created when the service is unknown or not enabled, when no provider
    is approved, when the item isn't the member's or isn't waiting for payment, or
    when the provider refuses: the transaction is rolled back. A member who comes back
    to an item with a pending payment gets that payment again, not a second one.
    """
    if service not in chargeable.SERVICES:
        raise ValidationError({"service": ["Unknown service."]})
    if not chargeable.is_enabled(service):
        raise ProviderUnavailable(SERVICE_NOT_ENABLED_MESSAGE)
    provider = get_provider()
    if provider.name == "disabled":
        raise ProviderUnavailable(NOT_APPROVED_MESSAGE)

    with transaction.atomic():
        # Locks the item, so two clicks at once can't start two payments.
        charge = chargeable.resolve_charge(service, user, object_id)
        existing = (
            Payment.objects.select_for_update()
            .filter(
                user=user,
                purpose=service,
                purpose_id=object_id,
                status=Payment.Status.PENDING,
                provider=provider.name,
                amount=charge.amount,
                currency=charge.currency,
            )
            .exclude(checkout_url="")
            .order_by("-created_at", "-id")
            .first()
        )
        if existing is not None:
            return existing, False

        payment = create_payment(
            user=user,
            purpose=service,
            purpose_id=object_id,
            amount=charge.amount,
            currency=charge.currency,
            provider=provider.name,
            actor=user,
            request=request,
        )
        # A refusal raises and rolls the payment back with everything else.
        session = provider.start(payment)
        payment.checkout_url = session.checkout_url
        payment.save(update_fields=["checkout_url", "updated_at"])
    logger.info(
        "Started payment %s for %s %s via %s",
        payment.local_reference,
        service,
        object_id,
        provider.name,
    )
    return payment, True
