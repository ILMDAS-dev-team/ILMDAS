"""Keep card numbers and secrets out of logs, audit records and storage (ILMDAS-67).

ILMDAS never takes card details: payers enter them on the provider's hosted page. This
module is the safety net for when one slips through anyway, for example a card number
typed into a reference field or a provider key inside an error message.

- ``find_card_number`` spots a card number (PAN) in free text.
- ``redact_text`` masks card numbers and secret-looking values in a string.
- ``redact_data`` does the same through dicts and lists, masking whole values under
  sensitive keys. The audit trail uses it (``sanitize_audit_details``).
- ``RedactingFilter`` applies ``redact_text`` to every log record a handler writes.
"""

from __future__ import annotations

import logging
import re
from typing import Any

REDACTED = "[REDACTED]"

# A key holding any of these, once lower-cased with "_" and "-" removed, is sensitive.
SENSITIVE_KEY_PARTS = (
    "password",
    "secret",
    "token",
    "credential",
    "apikey",
    "privatekey",
    "authorization",
    "cookie",
    "session",
    "otp",
    "cardnumber",
    "cvv",
    "cvc",
)
# Short card keys that would match innocent words ("company" holds "pan") are compared
# whole, after the same normalisation.
SENSITIVE_KEYS_EXACT = frozenset(
    {"card", "pan", "cardpan", "cardexpiry", "expiry", "expirydate", "securitycode"}
)

# 13 to 19 digits, optionally grouped by single spaces or dashes, not part of a longer
# number. The Luhn check below drops most order numbers and phone numbers.
_CARD_CANDIDATE = re.compile(r"(?<![\d-])\d(?:[ -]?\d){12,18}(?![\d-])")

# key=value, key: value and "key": "value" where the key looks secret.
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)(\b[\w-]*(?:password|secret|token|api[_-]?key|private[_-]?key|cvv|cvc)[\w-]*"
    r"[\"']?\s*[:=]\s*[\"']?)([^\s\"',;&}]+)"
)
# "Authorization: Bearer abc", "Bearer abc".
_BEARER = re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]+")
# Chapa API keys, e.g. CHASECK_TEST-abc123 and CHAPUBK-abc123.
_CHAPA_KEY = re.compile(r"\bCHA(?:SECK|PUBK)(?:_TEST)?-[A-Za-z0-9]+")


def _luhn_ok(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char)
        if index % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


def find_card_number(text: str) -> str | None:
    """Return the first card-number-like run in ``text``, or None."""
    for match in _CARD_CANDIDATE.finditer(text):
        digits = re.sub(r"\D", "", match.group())
        if 13 <= len(digits) <= 19 and _luhn_ok(digits):
            return match.group()
    return None


def _mask_card(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group())
    if 13 <= len(digits) <= 19 and _luhn_ok(digits):
        return REDACTED
    return match.group()


def redact_text(text: str) -> str:
    """Mask card numbers, bearer tokens, provider keys and secret assignments."""
    text = _CARD_CANDIDATE.sub(_mask_card, text)
    text = _BEARER.sub(lambda m: m.group(1) + REDACTED, text)
    text = _CHAPA_KEY.sub(REDACTED, text)
    return _SECRET_ASSIGNMENT.sub(lambda m: m.group(1) + REDACTED, text)


def is_sensitive_key(key: Any) -> bool:
    normalized = str(key).lower().replace("_", "").replace("-", "")
    return normalized in SENSITIVE_KEYS_EXACT or any(
        part in normalized for part in SENSITIVE_KEY_PARTS
    )


def redact_data(data: Any) -> Any:
    """Recursively mask values under sensitive keys and card numbers inside strings."""
    if isinstance(data, dict):
        return {
            key: REDACTED if is_sensitive_key(key) else redact_data(value)
            for key, value in data.items()
        }
    if isinstance(data, list | tuple):
        return [redact_data(item) for item in data]
    if isinstance(data, str):
        return redact_text(data)
    return data


class RedactingFilter(logging.Filter):
    """Mask secrets in a log record before any handler formats it.

    Attached to the handlers in ``settings.LOGGING``, so it covers every logger that
    propagates to them. The message is rendered with its arguments first, so a card
    number passed as an argument is masked too; exception text is rendered and masked
    the same way. Never drops a record.
    """

    _formatter = logging.Formatter()

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # A broken format string: keep the raw template.
            message = str(record.msg)
        record.msg = redact_text(message)
        record.args = None
        if record.exc_info and not record.exc_text:
            record.exc_text = self._formatter.formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = redact_text(record.exc_text)
        if record.stack_info:
            record.stack_info = redact_text(record.stack_info)
        return True


def validate_no_card_number(value: str) -> None:
    """Model and serializer validator: refuse text holding a card number."""
    from django.core.exceptions import ValidationError

    if value and find_card_number(str(value)):
        raise ValidationError(
            "Card numbers must not be entered here. Card details go on the "
            "payment provider's page only.",
            code="card_number",
        )


def card_fields_in(data: Any) -> list[str]:
    """Names of submitted fields that look like card data (``card_number``, ``cvv``…)."""
    if not hasattr(data, "keys"):
        return []
    card_parts = ("cardnumber", "cvv", "cvc")
    found = []
    for key in data:
        normalized = str(key).lower().replace("_", "").replace("-", "")
        if normalized in SENSITIVE_KEYS_EXACT or any(part in normalized for part in card_parts):
            found.append(str(key))
    return sorted(found)
