"""Tests for the notification delivery boundary."""

from __future__ import annotations

import pytest
from apps.notifications.models import NotificationChannel, NotificationMessage, NotificationStatus
from apps.notifications.services import send_email
from apps.notifications.testing import RecordingProvider


@pytest.fixture(autouse=True)
def clear_recorded_messages():
    RecordingProvider.messages.clear()
    yield
    RecordingProvider.messages.clear()


@pytest.mark.django_db
def test_send_email_records_sent_when_provider_approved(settings):
    settings.NOTIFICATION_EMAIL_PROVIDER = "apps.notifications.testing.RecordingProvider"

    message = send_email(
        template="accounts.password_reset",
        recipient="chaltu@example.org",
        subject="Reset your ILMDAS password",
        body="use-this-link-once",
    )

    assert message.status == NotificationStatus.SENT
    assert message.channel == NotificationChannel.EMAIL
    assert message.recipient == "chaltu@example.org"
    assert RecordingProvider.messages[0]["recipient"] == "chaltu@example.org"
    assert "use-this-link-once" in RecordingProvider.messages[0]["body"]


@pytest.mark.django_db
def test_send_email_records_failure_when_no_provider(settings):
    settings.NOTIFICATION_EMAIL_PROVIDER = ""

    message = send_email(
        template="accounts.password_reset",
        recipient="chaltu@example.org",
        subject="Reset your ILMDAS password",
        body="use-this-link-once",
    )

    assert message.status == NotificationStatus.FAILED
    assert "No approved notification provider" in message.error
    assert RecordingProvider.messages == []


@pytest.mark.django_db
def test_send_email_records_failure_when_provider_raises(settings, monkeypatch):
    class BrokenProvider:
        def send(self, *, recipient, subject, body):
            raise RuntimeError("smtp down")

    monkeypatch.setattr("apps.notifications.services.get_email_provider", lambda: BrokenProvider())

    message = send_email(
        template="accounts.password_reset",
        recipient="chaltu@example.org",
        subject="Reset your ILMDAS password",
        body="use-this-link-once",
    )

    assert message.status == NotificationStatus.FAILED
    assert message.error == "RuntimeError"
    assert NotificationMessage.objects.count() == 1


@pytest.mark.django_db
def test_file_outbox_writes_private_message_in_development(settings, tmp_path):
    settings.ENVIRONMENT = "development"
    settings.NOTIFICATION_EMAIL_OUTBOX_DIR = str(tmp_path / "outbox")
    settings.NOTIFICATION_EMAIL_PROVIDER = "apps.notifications.providers.FileOutboxEmailProvider"

    message = send_email(
        template="accounts.password_reset",
        recipient="chaltu@example.org",
        subject="Reset your ILMDAS password",
        body="use-this-link-once",
    )

    assert message.status == NotificationStatus.SENT
    written = list((tmp_path / "outbox").glob("*.eml"))
    assert len(written) == 1
    assert "use-this-link-once" in written[0].read_text(encoding="utf-8")
    assert written[0].stat().st_mode & 0o777 == 0o600
