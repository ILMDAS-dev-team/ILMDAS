"""Test double for the notification boundary.

``RecordingProvider`` captures the last ``send`` arguments so tests can assert what
would have been delivered without actually sending email.
"""

from __future__ import annotations

from .providers import EmailProvider


class RecordingProvider(EmailProvider):
    """Records each ``send`` call in a class-level list for test assertions."""

    messages: list[dict[str, str]] = []

    def send(self, *, recipient: str, subject: str, body: str) -> None:
        self.messages.append({"recipient": recipient, "subject": subject, "body": body})
