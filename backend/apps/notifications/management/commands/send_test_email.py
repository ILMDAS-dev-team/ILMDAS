"""Send a test email through the configured notification provider.

Use this in staging to confirm the Brevo (or SMTP) configuration before relying on
password-reset delivery. The command prints only the recipient and record id; the
message body contains no secret.
"""

from __future__ import annotations

from apps.notifications.models import NotificationStatus
from apps.notifications.services import send_email
from django.core.management.base import BaseCommand, CommandError

TEST_SUBJECT = "ILMDAS email delivery test"
TEST_BODY = "This is a test message from ILMDAS. No action is required."


class Command(BaseCommand):
    help = "Send a test email through the configured notification provider."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--to",
            required=True,
            help="Recipient address that should receive the test message.",
        )

    def handle(self, *args, **options) -> None:
        recipient = options["to"]
        message = send_email(
            template="notifications.test",
            recipient=recipient,
            subject=TEST_SUBJECT,
            body=TEST_BODY,
        )
        if message.status != NotificationStatus.SENT:
            raise CommandError(f"Delivery failed: {message.error}")

        self.stdout.write(self.style.SUCCESS(f"Sent test email (message {message.pk})."))
