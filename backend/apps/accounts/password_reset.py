"""Password-reset tokens and delivery (FR-SEC-002).

The raw token exists only in the email link and in memory while the request is being
handled. The database stores a SHA-256 digest, never the secret itself.
"""

from __future__ import annotations

import binascii
import hashlib
import secrets
from datetime import timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from apps.notifications.models import NotificationMessage, NotificationStatus
from apps.notifications.services import run_in_background, send_email

from .models import PasswordResetToken, User

RESET_EMAIL_TEMPLATE = "accounts.password_reset"
DEFAULT_TOKEN_TTL_SECONDS = 30 * 60


def _token_ttl_seconds() -> int:
    return int(getattr(settings, "PASSWORD_RESET_TOKEN_TTL_SECONDS", DEFAULT_TOKEN_TTL_SECONDS))


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _decode_uid(uid: str) -> int | None:
    try:
        value = urlsafe_base64_decode(uid).decode("utf-8")
        return int(value)
    except (binascii.Error, TypeError, UnicodeDecodeError, ValueError, OverflowError):
        return None


def build_password_reset_url(user: User, raw_token: str) -> str:
    """The public reset link. It contains the one-time secret, so never log it."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    query = urlencode({"uid": uid, "token": raw_token})
    base_url = getattr(settings, "FRONTEND_BASE_URL", "http://localhost:3010").rstrip("/")
    return f"{base_url}/reset-password?{query}"


def issue_password_reset_token(user: User) -> tuple[PasswordResetToken, str]:
    """Create a new token and invalidate any earlier unused token for this user."""
    raw_token = secrets.token_urlsafe(32)
    now = timezone.now()
    expires_at = now + timedelta(seconds=_token_ttl_seconds())

    PasswordResetToken.objects.filter(user=user, used_at__isnull=True).update(used_at=now)
    token = PasswordResetToken.objects.create(
        user=user,
        token_hash=_hash_token(raw_token),
        expires_at=expires_at,
    )
    return token, raw_token


def find_password_reset_token(uid: str, raw_token: str) -> PasswordResetToken | None:
    """Resolve a still-valid token without consuming it."""
    user_id = _decode_uid(uid)
    if user_id is None or not raw_token:
        return None
    return (
        PasswordResetToken.objects.select_related("user")
        .filter(
            user_id=user_id,
            user__is_active=True,
            token_hash=_hash_token(raw_token),
            used_at__isnull=True,
            expires_at__gt=timezone.now(),
        )
        .first()
    )


def invalidate_password_reset_tokens(user: User) -> None:
    PasswordResetToken.objects.filter(user=user, used_at__isnull=True).update(
        used_at=timezone.now()
    )


def complete_password_reset(token_id: int, new_password: str) -> User | None:
    """Consume the token and store the new password atomically.

    Returns None when the token was used or expired between validation and this call,
    so the caller can return the same "invalid or expired" response.
    """
    now = timezone.now()
    with transaction.atomic():
        # Lock the account first so two different links for the same user cannot
        # race and both change the password.
        owner = (
            PasswordResetToken.objects.filter(pk=token_id).values_list("user_id", flat=True).first()
        )
        if owner is None:
            return None
        user = User.objects.select_for_update().filter(pk=owner, is_active=True).first()
        if user is None:
            return None

        token = (
            PasswordResetToken.objects.select_for_update()
            .filter(pk=token_id, used_at__isnull=True, expires_at__gt=now)
            .first()
        )
        if token is None:
            return None

        user.set_password(new_password)
        user.save(update_fields=["password", "updated_at"])

        token.used_at = now
        token.save(update_fields=["used_at"])
        PasswordResetToken.objects.filter(user=user, used_at__isnull=True).exclude(
            pk=token.pk
        ).update(used_at=now)
        return user


def send_password_reset_email(
    user: User, raw_token: str, *, background: bool = False
) -> NotificationMessage:
    """Hand the reset message to the notification boundary.

    Delivery is recorded by the boundary. Outside development the API response stays
    generic even when delivery fails, so an attacker cannot learn whether the address
    exists. Development can opt into account-existence disclosure for debugging.
    """

    reset_url = build_password_reset_url(user, raw_token)
    ttl_minutes = max(1, _token_ttl_seconds() // 60)
    subject = "Reset your ILMDAS password"
    body = (
        f"Hello {user.get_full_name() or user.get_username()},\n\n"
        "Someone asked to reset the password for your ILMDAS account. "
        f"Use this link within {ttl_minutes} minutes:\n\n"
        f"{reset_url}\n\n"
        "The link can be used once. If you did not ask for this, you can ignore "
        "this message; your password has not changed.\n"
    )
    return send_email(
        template=RESET_EMAIL_TEMPLATE,
        recipient=user.email,
        subject=subject,
        body=body,
        background=background,
    )


def queue_password_reset_email(user: User) -> None:
    """Issue the token and deliver the link in the notification worker.

    Doing the token reads and writes off the request thread keeps the known-address
    path's database work close to the unknown-address path (ILMDAS-30 review).
    """
    run_in_background(_issue_and_deliver_password_reset, user.pk)


def _issue_and_deliver_password_reset(user_id: int) -> None:
    user = User.objects.filter(pk=user_id, is_active=True).first()
    if user is None or not user.email:
        return
    _token, raw_token = issue_password_reset_token(user)
    message = send_password_reset_email(user, raw_token)
    if message.status != NotificationStatus.SENT:
        # Nothing reached the user, so the link must not stay redeemable.
        invalidate_password_reset_tokens(user)
