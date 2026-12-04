"""Tests for the notification delivery boundary."""

from __future__ import annotations

import threading
import time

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
def test_email_backend_provider_sends_through_configured_mail_backend(settings):
    settings.NOTIFICATION_EMAIL_PROVIDER = "apps.notifications.providers.EmailBackendProvider"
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
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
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
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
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


@pytest.mark.django_db
def test_email_backend_provider_sends_through_brevo_test_backend(settings):
    settings.NOTIFICATION_EMAIL_PROVIDER = "apps.notifications.providers.EmailBackendProvider"
    settings.EMAIL_BACKEND = "anymail.backends.test.EmailBackend"
    settings.BREVO_API_KEY = "test-brevo-key"  # pragma: allowlist secret
    settings.ANYMAIL = {"BREVO_API_KEY": settings.BREVO_API_KEY}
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
    assert "use-this-link-once" in mail.outbox[0].body


@pytest.mark.django_db
def test_brevo_provider_records_failure_when_api_key_is_missing(settings):
    settings.NOTIFICATION_EMAIL_PROVIDER = "apps.notifications.providers.BrevoEmailProvider"
    settings.EMAIL_BACKEND = "anymail.backends.brevo.EmailBackend"
    settings.BREVO_API_KEY = ""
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
def test_send_test_email_command_reports_success(settings, capsys):
    from django.core.management import call_command

    settings.NOTIFICATION_EMAIL_PROVIDER = "apps.notifications.testing.RecordingProvider"

    call_command("send_test_email", to="chaltu@example.org")

    out = capsys.readouterr().out
    assert "Sent test email (message " in out
    assert "chaltu@example.org" not in out
    assert RecordingProvider.messages[0]["recipient"] == "chaltu@example.org"
    assert RecordingProvider.messages[0]["subject"] == "ILMDAS email delivery test"


@pytest.mark.django_db
def test_brevo_provider_rejects_a_different_backend(settings):
    settings.NOTIFICATION_EMAIL_PROVIDER = "apps.notifications.providers.BrevoEmailProvider"
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.BREVO_API_KEY = "test-brevo-key"  # pragma: allowlist secret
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
def test_background_email_delivery_returns_pending_then_calls_provider(settings, monkeypatch):
    delivered = threading.Event()

    class SlowProvider:
        def __init__(self):
            self.messages: list[dict[str, str]] = []

        def send(self, *, recipient, subject, body):
            time.sleep(0.2)
            self.messages.append({"recipient": recipient, "subject": subject, "body": body})
            delivered.set()

    provider = SlowProvider()
    monkeypatch.setattr("apps.notifications.services.get_email_provider", lambda: provider)
    # The worker's database update is covered by the synchronous tests; this test
    # focuses on dispatch, which happens before the request would return.
    monkeypatch.setattr(NotificationMessage, "mark_sent", lambda self: None)

    message = send_email(
        template="accounts.password_reset",
        recipient="chaltu@example.org",
        subject="Reset your ILMDAS password",
        body="use-this-link-once",
        background=True,
    )

    assert message.status == NotificationStatus.PENDING
    assert delivered.wait(timeout=2)
    assert provider.messages[0]["recipient"] == "chaltu@example.org"


@pytest.mark.django_db
def test_background_delivery_keeps_the_callers_status_pending(settings, monkeypatch):
    settings.NOTIFICATION_EMAIL_PROVIDER = "apps.notifications.testing.RecordingProvider"

    class InlineExecutor:
        """Run the worker immediately so the race is deterministic."""

        def submit(self, fn, *args, **kwargs):
            fn(*args, **kwargs)

    monkeypatch.setattr("apps.notifications.services._executor", InlineExecutor())

    message = send_email(
        template="accounts.password_reset",
        recipient="chaltu@example.org",
        subject="Reset your ILMDAS password",
        body="use-this-link-once",
        background=True,
    )

    assert message.status == NotificationStatus.PENDING
    assert NotificationMessage.objects.get(pk=message.pk).status == NotificationStatus.SENT
