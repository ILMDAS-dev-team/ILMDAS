"""Delivery through the notification boundary.

Every attempt is recorded, including the failure when no provider is configured.
The caller gets the record so it can audit delivery separately from the user-facing
response (which stays enumeration-safe outside development).

The message ``body`` is never stored or logged: it can contain a one-time reset secret.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from django.db import close_old_connections

from .models import NotificationChannel, NotificationMessage, NotificationStatus
from .providers import get_email_provider

logger = logging.getLogger("ilmdas.notifications")

# Password-reset requests offload delivery here so an existing address does not take
# measurably longer than a missing one. A durable queue is the next step at higher
# volume; the delivery record still makes every attempt auditable.
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ilmdas-notify")


def _deliver(
    message: NotificationMessage,
    *,
    recipient: str,
    subject: str,
    body: str,
) -> None:
    provider = get_email_provider()
    if provider is None:
        message.mark_failed("No approved notification provider is configured.")
        logger.warning(
            "notification_not_sent template=%s message_id=%s reason=no_provider",
            message.template,
            message.pk,
        )
        return

    try:
        provider.send(recipient=recipient, subject=subject, body=body)
    except Exception as exc:  # noqa: BLE001 - the boundary records any provider failure
        message.mark_failed(exc.__class__.__name__)
        logger.warning(
            "notification_not_sent template=%s message_id=%s reason=provider_error",
            message.template,
            message.pk,
        )
        return

    message.mark_sent()


def _deliver_in_worker(
    message: NotificationMessage,
    *,
    recipient: str,
    subject: str,
    body: str,
) -> None:
    close_old_connections()
    try:
        _deliver(message, recipient=recipient, subject=subject, body=body)
    finally:
        close_old_connections()


def run_in_background(func: Callable[..., None], /, *args: Any, **kwargs: Any) -> None:
    """Run ``func`` in the shared notification worker with fresh DB connections.

    Callers use this for work that must not add measurable latency to a request, such
    as issuing a password-reset token (ILMDAS-30).
    """
    _executor.submit(_run_in_worker, func, *args, **kwargs)


def _run_in_worker(func: Callable[..., None], *args: Any, **kwargs: Any) -> None:
    close_old_connections()
    try:
        func(*args, **kwargs)
    finally:
        close_old_connections()


def send_email(
    *,
    template: str,
    recipient: str,
    subject: str,
    body: str,
    background: bool = False,
) -> NotificationMessage:
    """Send an email, or record why it could not be sent.

    ``body`` is never stored or logged: it can contain a one-time secret. With
    ``background=True`` the record is returned as ``pending`` and a worker updates it.
    """
    message = NotificationMessage.objects.create(
        channel=NotificationChannel.EMAIL,
        template=template,
        recipient=recipient,
        status=NotificationStatus.PENDING if background else NotificationStatus.FAILED,
    )

    if background:
        # Hand a separate instance to the worker so the caller keeps the queued status
        # even if a fast provider finishes before the response is rendered.
        worker_message = NotificationMessage.objects.get(pk=message.pk)
        _executor.submit(
            _deliver_in_worker,
            worker_message,
            recipient=recipient,
            subject=subject,
            body=body,
        )
        return message

    _deliver(message, recipient=recipient, subject=subject, body=body)
    return message
