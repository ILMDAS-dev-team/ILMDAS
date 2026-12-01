"""Tests for the notification delivery boundary."""

from __future__ import annotations

import pytest
from apps.notifications.models import NotificationChannel, NotificationMessage, NotificationStatus
from apps.notifications.services import send_email
from apps.notifications.testing import RecordingProvider
from django.core import mail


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
def test_smtp_provider_sends_through_configured_mail_backend(settings):
    settings.NOTIFICATION_EMAIL_PROVIDER = "apps.notifications.providers.SmtpEmailProvider"
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.EMAIL_HOST = "smtp.example.org"
    settings.DEFAULT_FROM_EMAIL = "noreply@example.org"
    mail.outbox.clear()

    message = send_email(
        template="accounts.password_reset",
        recipient="chaltu@example.org",
        subject="Reset your ILMDAS password",
        body="use-this-link-once",
    )

    assert message.status == NotificationStatus.SENT
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["chaltu@example.org"]
    assert mail.outbox[0].from_email == "noreply@example.org"
    assert mail.outbox[0].subject == "Reset your ILMDAS password"
    assert "use-this-link-once" in mail.outbox[0].body


@pytest.mark.django_db
def test_smtp_provider_records_failure_when_host_is_missing(settings):
    settings.NOTIFICATION_EMAIL_PROVIDER = "apps.notifications.providers.SmtpEmailProvider"
    settings.EMAIL_HOST = ""
    settings.DEFAULT_FROM_EMAIL = "noreply@example.org"

    message = send_email(
        template="accounts.password_reset",
        recipient="chaltu@example.org",
        subject="Reset your ILMDAS password",
        body="use-this-link-once",
    )

    assert message.status == NotificationStatus.FAILED
    assert message.error == "RuntimeError"


@pytest.mark.django_db
def test_smtp_provider_records_failure_when_password_is_missing(settings):
    settings.NOTIFICATION_EMAIL_PROVIDER = "apps.notifications.providers.SmtpEmailProvider"
    settings.EMAIL_HOST = "smtp.example.org"
    settings.EMAIL_HOST_USER = "chaltu@example.org"
    settings.EMAIL_HOST_PASSWORD = ""
    settings.DEFAULT_FROM_EMAIL = "noreply@example.org"

    message = send_email(
        template="accounts.password_reset",
        recipient="chaltu@example.org",
        subject="Reset your ILMDAS password",
        body="use-this-link-once",
    )

    assert message.status == NotificationStatus.FAILED
    assert message.error == "RuntimeError"
