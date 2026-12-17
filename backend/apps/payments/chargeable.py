"""Services a member can pay for online, and what each one costs (ILMDAS-63).

A service is payable only when it is listed here **and** an administrator has enabled
it in ``settings.PAYMENTS_ENABLED_SERVICES`` (empty until the fees are approved). The
amount and currency always come from the service itself, never from the browser.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.conf import settings
from rest_framework.exceptions import NotFound, ValidationError

from apps.core.exceptions import Conflict
from apps.membership.models import MembershipRequest


@dataclass(frozen=True)
class Charge:
    amount: Decimal
    currency: str
    description: str


def _membership_request(user: Any, object_id: int) -> Charge:
    """The fee of the member's own membership request. Locks the request row."""
    try:
        membership_request = (
            MembershipRequest.objects.select_for_update()
            .select_related("plan")
            .get(pk=object_id, user=user)
        )
    except MembershipRequest.DoesNotExist:
        raise NotFound("This membership request was not found.") from None
    if membership_request.status != MembershipRequest.Status.AWAITING_PAYMENT:
        raise Conflict("This membership request is not waiting for payment.")
    if membership_request.amount <= 0:
        raise Conflict("This membership request has nothing to pay.")
    return Charge(
        amount=membership_request.amount,
        currency=membership_request.currency,
        description=f"Membership: {membership_request.plan.name}",
    )


# Service name (a ``Payment.Purpose`` value) -> how to price it.
SERVICES: dict[str, Callable[[Any, int], Charge]] = {
    "membership_request": _membership_request,
}


def is_enabled(service: str) -> bool:
    return service in SERVICES and service in settings.PAYMENTS_ENABLED_SERVICES


def resolve_charge(service: str, user: Any, object_id: int) -> Charge:
    """Price ``object_id`` of ``service`` for ``user``. Call inside a transaction."""
    if service not in SERVICES:
        raise ValidationError({"service": ["Unknown service."]})
    return SERVICES[service](user, object_id)
