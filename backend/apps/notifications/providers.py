"""Provider boundary for outbound notifications.

No email or SMS provider is approved by default. A deployment opts in by setting
``NOTIFICATION_EMAIL_PROVIDER`` to the dotted path of a class (or callable) with a
``send(recipient=…, subject=…, body=…)`` method.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol
from uuid import uuid4

from django.conf import settings
from django.utils import timezone
from django.utils.module_loading import import_string


class EmailProvider(Protocol):
    """Contract for an approved email provider."""

    def send(self, *, recipient: str, subject: str, body: str) -> None: ...


class FileOutboxEmailProvider:
    """Development-only provider that writes messages to a private local outbox.

    The file can contain a one-time reset link, so it is never logged and is created
    with owner-only permissions. Do not enable this provider outside development.
    """

    def send(self, *, recipient: str, subject: str, body: str) -> None:
        if getattr(settings, "ENVIRONMENT", "development") != "development":
            raise RuntimeError("FileOutboxEmailProvider is only available in development.")

        outbox_value = getattr(settings, "NOTIFICATION_EMAIL_OUTBOX_DIR", "")
        if not outbox_value:
            raise RuntimeError("NOTIFICATION_EMAIL_OUTBOX_DIR is not configured.")

        outbox = Path(outbox_value)
        outbox.mkdir(mode=0o700, parents=True, exist_ok=True)
        filename = f"{timezone.now():%Y%m%d%H%M%S%f}-{uuid4().hex}.eml"
        message_file = outbox / filename
        message_file.write_text(
            f"To: {recipient}\nSubject: {subject}\n\n{body}",
            encoding="utf-8",
        )
        message_file.chmod(0o600)


def get_email_provider() -> EmailProvider | None:
    """Return the configured provider, or None when none has been approved."""
    path = getattr(settings, "NOTIFICATION_EMAIL_PROVIDER", "")
    if not path:
        return None
    provider = import_string(path)
    if isinstance(provider, type):
        return provider()
    return provider
