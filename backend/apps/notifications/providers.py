"""Provider boundary for outbound notifications.

Email is delivered through SMTP by default. A deployment can override
``NOTIFICATION_EMAIL_PROVIDER`` with the dotted path of another class (or callable)
that has a ``send(recipient=…, subject=…, body=…)`` method.
"""

from __future__ import annotations

from typing import Protocol

from django.conf import settings
from django.core.mail import send_mail
from django.utils.module_loading import import_string


class EmailProvider(Protocol):
    """Contract for an approved email provider."""

    def send(self, *, recipient: str, subject: str, body: str) -> None: ...


class SmtpEmailProvider:
    """Send email through the SMTP settings configured for this deployment."""

    def send(self, *, recipient: str, subject: str, body: str) -> None:
        host = getattr(settings, "EMAIL_HOST", "")
        from_email = getattr(settings, "DEFAULT_FROM_EMAIL", "")
        if not host:
            raise RuntimeError("EMAIL_HOST is not configured.")
        if not from_email:
            raise RuntimeError("DEFAULT_FROM_EMAIL is not configured.")
        if getattr(settings, "EMAIL_HOST_USER", "") and not getattr(
            settings, "EMAIL_HOST_PASSWORD", ""
        ):
            raise RuntimeError("EMAIL_HOST_PASSWORD is not configured.")

        send_mail(
            subject,
            body,
            from_email,
            [recipient],
            fail_silently=False,
        )


def get_email_provider() -> EmailProvider | None:
    """Return the configured provider, or None when delivery is disabled."""
    path = getattr(settings, "NOTIFICATION_EMAIL_PROVIDER", "")
    if not path:
        return None
    provider = import_string(path)
    if isinstance(provider, type):
        return provider()
    return provider
