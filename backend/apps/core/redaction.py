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

# A run of digit groups joined by short separators: "4111 1111 1111 1111",
# "4111.1111.1111.1111", "4111 - 1111 - 1111 - 1111", "4111/1111/1111/1111".
_DIGIT_RUN = re.compile(r"\d+(?:[ .\-/]{1,3}\d+)*")
_DIGIT_GROUP = re.compile(r"\d+")

# Issuer prefixes (IIN ranges) of the card brands in use: Visa, Mastercard, Amex,
# Discover, JCB, Diners, UnionPay and Maestro. Used only to refuse input, where a
# false alarm would block a genuine reference.
_CARD_PREFIX = re.compile(
    r"^(?:4|5[1-5]|2(?:22[1-9]|2[3-9]\d|[3-6]\d\d|7[01]\d|720)|3[47]|30[0-5]|3[689]"
    r"|35(?:2[89]|[3-8]\d)|6011|64[4-9]|65|62|50|5[6-8]|6304|67)"
)

# key=value, key: value and "key": "value" where the key looks secret. A quoted value
# is masked up to its closing quote, so a secret with spaces is masked whole.
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)(\b[\w-]*(?:password|secret|token|api[_-]?key|private[_-]?key|cvv|cvc)[\w-]*"
    r"[\"']?\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|[^\s\"',;&}]+)"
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


def _card_spans(text: str, *, strict: bool) -> list[tuple[int, int]]:
    """Positions of card numbers in ``text``.

    Each run of digit groups is searched for consecutive groups holding a card
    number, so a card next to other numbers ("ETB 100 4111 1111 1111 1111") is still
    found. Lenient mode (logs) takes any 13 to 19 digits that pass the Luhn check:
    masking a look-alike in a log is harmless. Strict mode (refusing input) also needs
    15 to 19 digits and a card-brand prefix, so account numbers (13 digits at CBE),
    receipt numbers and most transaction ids pass.
    """
    shortest = 15 if strict else 13
    spans: list[tuple[int, int]] = []
    for run in _DIGIT_RUN.finditer(text):
        groups = list(_DIGIT_GROUP.finditer(run.group()))
        first = 0
        while first < len(groups):
            digits = ""
            found = None
            for last in range(first, len(groups)):
                digits += groups[last].group()
                if len(digits) > 19:
                    break
                if (
                    len(digits) >= shortest
                    and _luhn_ok(digits)
                    and (not strict or _CARD_PREFIX.match(digits))
                ):
                    found = last
            if found is None:
                first += 1
                continue
            spans.append((run.start() + groups[first].start(), run.start() + groups[found].end()))
            first = found + 1
    return spans


def find_card_number(text: str, *, strict: bool = False) -> str | None:
    """Return the first card number in ``text``, or None. See ``_card_spans``."""
    spans = _card_spans(text, strict=strict)
    return text[spans[0][0] : spans[0][1]] if spans else None


def mask_card_numbers(text: str) -> str:
    """Replace every card number in ``text`` (lenient rules) with ``[REDACTED]``."""
    for start, end in reversed(_card_spans(text, strict=False)):
        text = text[:start] + REDACTED + text[end:]
    return text


def _mask_secret(match: re.Match[str]) -> str:
    value = match.group(2)
    quote = value[0] if value[:1] in ('"', "'") else ""
    return f"{match.group(1)}{quote}{REDACTED}{quote}"


def redact_text(text: str) -> str:
    """Mask card numbers, bearer tokens, provider keys and secret assignments."""
    text = mask_card_numbers(text)
    text = _BEARER.sub(lambda m: m.group(1) + REDACTED, text)
    text = _CHAPA_KEY.sub(REDACTED, text)
    return _SECRET_ASSIGNMENT.sub(_mask_secret, text)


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
    """Model and serializer validator: refuse text holding a card number.

    Uses the strict rules (card-brand prefix, 15 to 19 digits), so genuine bank
    account and receipt numbers are not refused by mistake.
    """
    from django.core.exceptions import ValidationError

    if value and find_card_number(str(value), strict=True):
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
