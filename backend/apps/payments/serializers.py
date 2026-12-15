"""Payment serializers (ILMDAS-66). Read-only: payments change only through ``services``."""

from __future__ import annotations

from rest_framework import serializers

from .models import Payment


class StaffPaymentSerializer(serializers.ModelSerializer):
    """A payment as staff see it when reconciling. There is no card data to show."""

    username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = Payment
        fields = [
            "id",
            "local_reference",
            "username",
            "purpose",
            "purpose_id",
            "amount",
            "currency",
            "provider",
            "channel",
            "provider_reference",
            "status",
            "created_at",
            "updated_at",
            "completed_at",
        ]
        read_only_fields = fields
