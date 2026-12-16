"""Card-number and secret redaction (ILMDAS-67, test ref PAY-03)."""

from __future__ import annotations

import logging

import pytest
from django.core.exceptions import ValidationError

from apps.audit.models import sanitize_audit_details
from apps.core.redaction import (
    REDACTED,
    RedactingFilter,
    card_fields_in,
    find_card_number,
    redact_data,
    redact_text,
    validate_no_card_number,
)

VISA = "4111111111111111"


@pytest.mark.parametrize(
    "text",
    [
        VISA,
        "4111 1111 1111 1111",
        "4111-1111-1111-1111",
        "paid with 5555555555554444 today",
        "amex 378282246310005",
    ],
)
def test_card_numbers_are_found(text):
    assert find_card_number(text)


@pytest.mark.parametrize(
    "text",
    [
        "4111111111111112",  # fails the Luhn check
        "RCPT-0001",
        "0911234567",  # a phone number: too short
        "PAY-3F9A0C1B2D4E5F60",
        "12345678901234567890123",  # longer than any card number
        "",
    ],
)
def test_other_numbers_are_left_alone(text):
    assert find_card_number(text) is None
    assert redact_text(text) == text


def test_redact_text_masks_cards_and_secrets():
    text = (
        f"card {VISA} Authorization: Bearer abc.def-123 key CHASECK_TEST-9f8e7d "
        'password=hunter2 "client_secret": "s3cr3t" ok=1'  # pragma: allowlist secret
    )

    redacted = redact_text(text)

    for secret in (VISA, "abc.def-123", "CHASECK_TEST-9f8e7d", "hunter2", "s3cr3t"):
        assert secret not in redacted
    assert "ok=1" in redacted
    assert REDACTED in redacted


def test_redact_data_masks_card_keys_but_not_lookalikes():
    data = {
        "card_number": VISA,
        "cvv": "123",
        "pan": "x",
        "expiry": "12/29",
        "company": "IQQO",
        "note": f"typed {VISA} by mistake",
        "nested": [{"api_key": "k"}],
    }

    redacted = redact_data(data)

    assert redacted["card_number"] == redacted["cvv"] == redacted["pan"] == REDACTED
    assert redacted["expiry"] == REDACTED
    assert redacted["company"] == "IQQO"
    assert VISA not in redacted["note"]
    assert redacted["nested"] == [{"api_key": REDACTED}]


def test_audit_details_are_sanitized_with_the_same_rules():
    assert sanitize_audit_details({"reference": VISA, "password": "x"}) == {
        "reference": REDACTED,
        "password": REDACTED,
    }


def test_validator_refuses_card_numbers_only():
    validate_no_card_number("RCPT-0001")
    validate_no_card_number("")
    with pytest.raises(ValidationError):
        validate_no_card_number(f"ref {VISA}")


def test_card_fields_are_spotted_by_name():
    submitted = {"card_number": 1, "CVV": 2, "expiry": 3, "method": 4, "company": 5}

    assert card_fields_in(submitted) == ["CVV", "card_number", "expiry"]
    assert card_fields_in(["not", "a", "dict"]) == []


def _record(msg, *args, exc_info=None) -> logging.LogRecord:
    return logging.LogRecord("ilmdas.test", logging.INFO, __file__, 1, msg, args, exc_info)


def test_filter_masks_message_arguments():
    record = _record("charged card %s for %s", VISA, "ETB 10")

    assert RedactingFilter().filter(record) is True
    assert record.getMessage() == f"charged card {REDACTED} for ETB 10"


def test_filter_masks_exception_text():
    try:
        raise ValueError(f"provider rejected {VISA}")
    except ValueError:
        import sys

        record = _record("payment failed", exc_info=sys.exc_info())

    RedactingFilter().filter(record)
    output = logging.Formatter().format(record)

    assert VISA not in output
    assert "provider rejected" in output


def test_filter_survives_a_broken_format_string():
    record = _record("100%% done %d", "not a number")

    assert RedactingFilter().filter(record) is True
    assert record.args is None
