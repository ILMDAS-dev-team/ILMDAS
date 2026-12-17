"""Shared serializer helpers."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from .redaction import card_fields_in


class RejectCardDataMixin:
    """Refuse a request that sends card fields (ILMDAS-67).

    ILMDAS never takes card details, so a ``card_number``, ``cvv`` or ``expiry`` field
    means a client is sending data it must not. The request is refused before
    validation, so the value is neither stored nor echoed back in the error.
    """

    def to_internal_value(self, data: Any) -> Any:
        if fields := card_fields_in(data):
            raise serializers.ValidationError(
                {field: ["Card details are not accepted by ILMDAS."] for field in fields}
            )
        return super().to_internal_value(data)  # type: ignore[misc]
