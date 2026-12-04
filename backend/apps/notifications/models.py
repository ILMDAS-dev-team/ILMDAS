"""Notification delivery boundary.

Stores one record per delivery attempt (template, recipient, channel, status, error,
timestamps). Deliberately stores no message body: a body can contain a one-time reset
secret and must never be persisted.
"""

from __future__ import annotations

from django.db import models
from django.utils import timezone


class NotificationChannel(models.TextChoices):
    EMAIL = "email", "Email"


class NotificationStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    SENT = "sent", "Sent"
    FAILED = "failed", "Failed"


class NotificationMessage(models.Model):
    """A recorded delivery attempt through the notification boundary."""

    channel = models.CharField(max_length=32, choices=NotificationChannel.choices)
    template = models.CharField(max_length=128)
    recipient = models.CharField(max_length=254)
    status = models.CharField(
        max_length=16,
        choices=NotificationStatus.choices,
        default=NotificationStatus.PENDING,
    )
    error = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["channel", "status", "created_at"],
                name="notificatio_channel_047823_idx",
            ),
            models.Index(
                fields=["recipient", "created_at"],
                name="notificatio_recipie_fda712_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.channel} {self.template} -> {self.recipient} ({self.status})"

    def mark_sent(self) -> None:
        self.status = NotificationStatus.SENT
        self.sent_at = timezone.now()
        self.save(update_fields=["status", "sent_at"])

    def mark_failed(self, error: str) -> None:
        self.status = NotificationStatus.FAILED
        self.error = error
        self.save(update_fields=["status", "error"])
