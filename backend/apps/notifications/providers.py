"""Provider boundary for outbound notifications.

Email is delivered through Django's configured ``EMAIL_BACKEND``. Local testing uses
SMTP; staging and production use a transactional API such as Brevo through
``django-anymail``. Moving between providers is a configuration change, so the
``send`` contract here stays the same.
"""

from __future__ import annotations

from typing import Protocol

from django.conf import settings
from django.core.mail import send_mail
from django.utils.module_loading import import_string

_BREVO_BACKEND_PREFIX = "anymail.backends.brevo"
_SMTP_BACKEND = "django.core.mail.backends.smtp.EmailBackend"


class EmailProvider(Protocol):
    """Contract for an approved email provider."""

    def send(self, *, recipient: str, subject: str, body: str) -> None: ...


class EmailBackendProvider:
    """Deliver through the Django email backend configured for this deployment.

    The backend decides whether the message leaves through SMTP or a transactional
    API (for example Brevo via django-anymail). Configuration mistakes are raised
    before any network call so the delivery record explains what is missing.
    """

    def send(self, *, recipient: str, subject: str, body: str) -> None:
        backend = getattr(settings, "EMAIL_BACKEND", "")
        from_email = getattr(settings, "DEFAULT_FROM_EMAIL", "")
        if not from_email:
            raise RuntimeError("DEFAULT_FROM_EMAIL is not configured.")

        if backend.startswith(_BREVO_BACKEND_PREFIX):
            if not getattr(settings, "BREVO_API_KEY", ""):
                raise RuntimeError("BREVO_API_KEY is not configured.")
        elif backend == _SMTP_BACKEND:
            if not getattr(settings, "EMAIL_HOST", ""):
                raise RuntimeError("EMAIL_HOST is not configured.")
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


class SmtpEmailProvider(EmailBackendProvider):
    """Delivery through SMTP. Kept for existing configurations."""

    def send(self, *, recipient: str, subject: str, body: str) -> None:
        if getattr(settings, "EMAIL_BACKEND", "") != _SMTP_BACKEND:
            raise RuntimeError("EMAIL_BACKEND must be the SMTP backend.")
        super().send(recipient=recipient, subject=subject, body=body)


class BrevoEmailProvider(EmailBackendProvider):
    """Delivery through the Brevo transactional API (django-anymail)."""

    def send(self, *, recipient: str, subject: str, body: str) -> None:
        if not getattr(settings, "EMAIL_BACKEND", "").startswith(_BREVO_BACKEND_PREFIX):
            raise RuntimeError("EMAIL_BACKEND must be the Brevo backend.")
        super().send(recipient=recipient, subject=subject, body=body)


def get_email_provider() -> EmailProvider | None:
    """Return the configured provider, or None when delivery is disabled."""
    path = getattr(settings, "NOTIFICATION_EMAIL_PROVIDER", "")
    if not path:
        return None
    provider = import_string(path)
    if isinstance(provider, type):
        return provider()
    return provider
