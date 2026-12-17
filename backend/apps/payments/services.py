"""Payment record workflows (ILMDAS-66).

``create_payment`` stores a pending payment with an explicit amount and currency.
``update_status`` moves it to a final status once, keeping the same local reference
and adding the provider's reference. ``start_payment`` lets a member pay for an
enabled service through the approved provider (ILMDAS-63). Provider adapters and callbacks (ILMDAS-63 to 65)
and the manual bank-transfer review (ILMDAS-525) go through these two functions.
"""

from __future__ import annotations

import logging
from contextlib import suppress
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from functools import partial
from typing import Any

from django.conf import settings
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
PAYMENT_STARTING_MESSAGE = (
    "A payment for this item is being started. Please wait a moment and try again."
)
PAYMENT_BEING_CONFIRMED_MESSAGE = (
    "An earlier online payment for this item may have gone through and is being "
    "confirmed. Please check again shortly, or ask at the library."
)
PAYMENT_CLOSED_MESSAGE = "This item was paid or closed while the payment was starting."

# A pending payment with no checkout link is still being started by another request.
# After this long its request is assumed lost and the payment is treated as stale.
STARTING_GRACE = timedelta(minutes=5)


def _pending_payments(service: str, object_id: int) -> list[Payment]:
    """Lock the item's pending payments. Call inside a transaction, after locking the item."""
    return list(
        Payment.objects.select_for_update()
        .filter(purpose=service, purpose_id=object_id, status=Payment.Status.PENDING)
        .order_by("-created_at", "-id")
    )


def _is_resumable(payment: Payment, provider_name: str, charge: chargeable.Charge) -> bool:
    """A recent checkout for the same provider and amount: hand the same link back."""
    window = timedelta(minutes=settings.PAYMENTS_CHECKOUT_RESUME_MINUTES)
    return (
        payment.provider == provider_name
        and payment.amount == charge.amount
        and payment.currency == charge.currency
        and bool(payment.checkout_url)
        and payment.created_at >= timezone.now() - window
    )


def _is_starting(payment: Payment) -> bool:
    return not payment.checkout_url and payment.created_at >= timezone.now() - STARTING_GRACE


def _settle_stale(payment: Payment, provider: Any) -> str:
    """Ask the provider how a stale pending payment ended; return the status to close it with.

    Runs outside any transaction: it may call the provider over the network.
    """
    if payment.provider != provider.name:
        # Started through a provider that is no longer configured: it can't be asked.
        return Payment.Status.CANCELLED
    outcome = provider.fetch_status(payment.local_reference)
    if outcome.status == Payment.Status.SUCCEEDED:
        # The member may have paid: leave it pending for the verified callback (ILMDAS-65)
        # or reconciliation (ILMDAS-526) instead of starting a second charge.
        raise Conflict(PAYMENT_BEING_CONFIRMED_MESSAGE)
    if outcome.status == Payment.Status.FAILED:
        return Payment.Status.FAILED
    # Expire the link on the provider first, so it can't be paid after it is closed here.
    if not provider.cancel(payment.local_reference):
        latest = provider.fetch_status(payment.local_reference)
        if latest.status == Payment.Status.SUCCEEDED:
            # Paid between the two calls.
            raise Conflict(PAYMENT_BEING_CONFIRMED_MESSAGE)
        if latest.status == Payment.Status.FAILED:
            return Payment.Status.FAILED
        logger.warning("Could not expire stale checkout %s", payment.local_reference)
    return Payment.Status.CANCELLED


def _expire_quietly(provider_name: str, local_references: list[str]) -> None:
    """Best effort: expire checkouts on the provider. Never raises; runs with no lock held.

    A link that could not be expired is logged. If it is still paid, the verified
    callback (ILMDAS-65) finds the closed payment and reconciliation (ILMDAS-526) refunds it.
    """
    try:
        provider = get_provider()
    except Exception:  # noqa: BLE001 - the payment is already closed locally
        logger.warning("No provider to expire checkouts %s", local_references)
        return
    if provider.name != provider_name:
        logger.warning("Provider changed: could not expire checkouts %s", local_references)
        return
    for reference in local_references:
        try:
            if not provider.cancel(reference):
                logger.warning("Provider refused to expire checkout %s", reference)
        except Exception:  # noqa: BLE001 - logged; reconciliation catches a late payment
            logger.warning("Could not reach the provider to expire checkout %s", reference)


def start_payment(
    *, user: Any, service: str, object_id: int, request: Any = None
) -> tuple[Payment, bool]:
    """Start (or resume) an online payment for one item of an enabled service.

    Returns the payment, with its ``checkout_url``, and whether it was created now.

    Nothing is created when the service is unknown or not enabled, when no provider is
    approved, or when the item isn't the member's or isn't waiting for payment.

    Concurrency: the item row is locked only for short database steps, and never
    while the provider is called. An item has at most one live checkout:
    - a recent one is handed back;
    - one still being started makes a second click wait (409);
    - stale ones are checked with the provider and closed before a new one is created.
    If the provider refuses, the new payment is kept as failed, so the attempt stays on
    record. Paying at the desk cancels open online payments
    (``cancel_open_payments``).
    """
    if service not in chargeable.SERVICES:
        raise ValidationError({"service": ["Unknown service."]})
    if not chargeable.is_enabled(service):
        raise ProviderUnavailable(SERVICE_NOT_ENABLED_MESSAGE)
    provider = get_provider()
    if provider.name == "disabled":
        raise ProviderUnavailable(NOT_APPROVED_MESSAGE)

    # 1. Under the item lock: resume a recent checkout, or find the stale ones.
    with transaction.atomic():
        charge = chargeable.resolve_charge(service, user, object_id)
        stale: list[Payment] = []
        for pending in _pending_payments(service, object_id):
            if _is_resumable(pending, provider.name, charge):
                return pending, False
            if _is_starting(pending):
                raise Conflict(PAYMENT_STARTING_MESSAGE)
            stale.append(pending)

    # 2. No lock held: ask the provider how the stale ones ended.
    closing = {payment.pk: _settle_stale(payment, provider) for payment in stale}

    # 3. Under the item lock again: close the stale ones and record the new payment.
    #    Anything that changed meanwhile (a second click, a desk payment) is re-checked.
    with transaction.atomic():
        charge = chargeable.resolve_charge(service, user, object_id)
        for pending in _pending_payments(service, object_id):
            if pending.pk in closing:
                update_status(pending, status=closing[pending.pk], actor=user, request=request)
            elif _is_resumable(pending, provider.name, charge):
                return pending, False
            else:
                raise Conflict(PAYMENT_STARTING_MESSAGE)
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

    # 4. No lock held: call the provider. The checkout link was never handed out, so a
    #    refused or timed-out start can't be paid; it is kept on record as failed.
    try:
        session = provider.start(payment)
    except Exception:
        # Already closed meanwhile (e.g. paid at the desk)? Then keep that status.
        with suppress(Conflict):
            update_status(payment, status=Payment.Status.FAILED, actor=user, request=request)
        # A timed-out start may still exist on the provider: expire it.
        _expire_quietly(provider.name, [payment.local_reference])
        raise

    # 5. Store the link, unless the item was paid or closed while the provider answered.
    with transaction.atomic():
        locked = Payment.objects.select_for_update().get(pk=payment.pk)
        closed_meanwhile = locked.status != Payment.Status.PENDING
        if not closed_meanwhile:
            locked.checkout_url = session.checkout_url
            locked.save(update_fields=["checkout_url", "updated_at"])
    if closed_meanwhile:
        # The link was never handed out; expire it on the provider too.
        _expire_quietly(provider.name, [payment.local_reference])
        raise Conflict(PAYMENT_CLOSED_MESSAGE)
    logger.info(
        "Started payment %s for %s %s via %s",
        locked.local_reference,
        service,
        object_id,
        provider.name,
    )
    return locked, True


def cancel_open_payments(
    *, purpose: str, purpose_id: int, actor: Any = None, request: Any = None
) -> int:
    """Cancel an item's pending online payments, because it was paid or closed another way.

    Call inside the transaction that settles the item, after locking the item (the same
    lock order as ``start_payment``). The member's link is never shown again, and after
    the commit the link is expired on the provider too. If that fails and a member still
    completes an old checkout in an open tab, the verified callback (ILMDAS-65) finds a
    cancelled payment and reconciliation (ILMDAS-526) refunds it.
    Returns how many were cancelled.
    """
    by_provider: dict[str, list[str]] = {}
    for pending in _pending_payments(purpose, purpose_id):
        update_status(pending, status=Payment.Status.CANCELLED, actor=actor, request=request)
        by_provider.setdefault(pending.provider, []).append(pending.local_reference)
    # Expire the links on the provider once committed: no network call under the lock.
    for provider_name, references in by_provider.items():
        transaction.on_commit(partial(_expire_quietly, provider_name, references))
    return sum(len(references) for references in by_provider.values())
