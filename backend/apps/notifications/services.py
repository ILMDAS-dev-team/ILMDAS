"""Delivery through the notification boundary.

Every attempt is recorded, including the failure when no provider is configured.
The caller gets the record so it can audit delivery separately from the user-facing
response (which stays enumeration-safe outside development).

The message ``body`` is never stored or logged: it can contain a one-time reset secret.
"""

from __future__ import annotations

import logging

from .models import NotificationChannel, NotificationMessage, NotificationStatus
from .providers import get_email_provider

logger = logging.getLogger("ilmdas.notifications")


def send_email(
    *,
    template: str,
    recipient: str,
    subject: str,
    body: str,
) -> NotificationMessage:
    """Send an email, or record why it could not be sent.

    ``body`` is never stored or logged: it can contain a one-time secret.
    """
    message = NotificationMessage.objects.create(
        channel=NotificationChannel.EMAIL,
        template=template,
        recipient=recipient,
        status=NotificationStatus.FAILED,
    )

    provider = get_email_provider()
    if provider is None:
        message.mark_failed("No approved notification provider is configured.")
        logger.warning(
            "notification_not_sent template=%s message_id=%s reason=no_provider",
            template,
            message.pk,
        )
        return message

    try:
        provider.send(recipient=recipient, subject=subject, body=body)
    except Exception as exc:  # noqa: BLE001 - the boundary records any provider failure
        message.mark_failed(exc.__class__.__name__)
        logger.warning(
            "notification_not_sent template=%s message_id=%s reason=provider_error",
            template,
            message.pk,
        )
        return message

    message.mark_sent()
    return message
