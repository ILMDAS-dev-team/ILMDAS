"""Payment serializers (ILMDAS-66, ILMDAS-63). Payments change only through ``services``."""

from __future__ import annotations

from rest_framework import serializers

from apps.core.serializers import RejectCardDataMixin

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


class StartPaymentSerializer(RejectCardDataMixin, serializers.Serializer):
    """What a member asks to pay for. No amount: the server prices the item itself."""

    service = serializers.CharField(max_length=32)
    id = serializers.IntegerField(min_value=1)


class MemberPaymentSerializer(serializers.ModelSerializer):
    """A started payment as the member sees it before leaving for the provider."""

    provider_label = serializers.CharField(source="get_provider_display", read_only=True)

    class Meta:
        model = Payment
        fields = [
            "local_reference",
            "purpose",
            "purpose_id",
            "amount",
            "currency",
            "status",
            "provider",
            "provider_label",
            "checkout_url",
            "created_at",
        ]
        read_only_fields = fields
