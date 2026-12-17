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
        "4111.1111.1111.1111",
        "4111  1111 1111 1111",
        "4111 - 1111 - 1111 - 1111",
        "4111/1111/1111/1111",
        "ETB 100 4111 1111 1111 1111",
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


def test_a_card_next_to_other_numbers_is_masked_alone():
    assert redact_text(f"ETB 100 {VISA} ref 42") == "ETB 100 [REDACTED] ref 42"


@pytest.mark.parametrize(
    "text",
    [
        '{"password": "correct horse battery staple"}',  # pragma: allowlist secret
        "client_secret='two words'",  # pragma: allowlist secret
    ],
)
def test_quoted_secrets_with_spaces_are_masked_whole(text):
    redacted = redact_text(text)

    for word in ("correct", "horse", "staple", "two", "words"):
        assert word not in redacted
    assert REDACTED in redacted


@pytest.mark.parametrize(
    "text",
    [
        "4000000000006",  # 13 digits
        "1000123456789",  # a CBE account number
        "9000000000000009",  # Luhn-valid, but no card brand starts with 9
        "30000000000004",  # 14 digits
    ],
)
def test_strict_mode_does_not_refuse_look_alikes(text):
    assert find_card_number(text, strict=True) is None
    validate_no_card_number(text)


@pytest.mark.parametrize(
    "text", [VISA, "378282246310005", "5555 5555 5555 4444", "2223003122003222"]
)
def test_strict_mode_refuses_real_card_numbers(text):
    assert find_card_number(text, strict=True)
    with pytest.raises(ValidationError):
        validate_no_card_number(text)


def test_gunicorn_logs_are_redacted():
    import io
    import logging.config
    import runpy
    from pathlib import Path

    from django.conf import settings

    conf = runpy.run_path(str(Path(settings.BASE_DIR) / "config" / "gunicorn.conf.py"))
    logging.config.dictConfig(conf["logconfig_dict"])
    access = logging.getLogger("gunicorn.access")
    stream = io.StringIO()
    for handler in access.handlers:
        handler.setStream(stream)  # type: ignore[attr-defined]
    try:
        access.info('%(h)s "%(r)s" %(s)s', {"h": "10.0.0.1", "r": f"GET /x?ref={VISA}", "s": "403"})
    finally:
        for handler in access.handlers:
            access.removeHandler(handler)

    assert '"GET /x?ref=[REDACTED]" 403' in stream.getvalue()
    assert VISA not in stream.getvalue()
