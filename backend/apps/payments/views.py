"""Payments API: the staff reconciliation list (ILMDAS-66) and channel status (ILMDAS-64)."""

from __future__ import annotations

from datetime import date, datetime, time

from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasRole

from .constants import PAYMENT_STAFF_ROLES
from .models import Payment
from .providers import channel_slots
from .serializers import StaffPaymentSerializer


class PaymentPagination(PageNumberPagination):
    page_size = 50
    max_page_size = 200
    page_size_query_param = "page_size"


def _parse_date(value: str, field: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError({field: ["Use the date format YYYY-MM-DD."]}) from exc


class StaffPaymentListView(ListAPIView):
    """Payments for reconciliation, filtered by ``?status=``, ``?date_from=`` and
    ``?date_to=`` (creation date, inclusive)."""

    permission_classes = [IsAuthenticated, HasRole]
    required_roles = PAYMENT_STAFF_ROLES
    serializer_class = StaffPaymentSerializer
    pagination_class = PaymentPagination

    def get_queryset(self):
        params = self.request.query_params
        payments = Payment.objects.select_related("user").order_by("-created_at", "-id")
        if wanted := params.get("status", "").strip():
            if wanted not in Payment.Status.values:
                choices = ", ".join(Payment.Status.values)
                raise ValidationError({"status": [f"Use one of: {choices}."]})
            payments = payments.filter(status=wanted)
        tz = timezone.get_current_timezone()
        if date_from := params.get("date_from", "").strip():
            start = datetime.combine(_parse_date(date_from, "date_from"), time.min, tz)
            payments = payments.filter(created_at__gte=start)
        if date_to := params.get("date_to", "").strip():
            end = datetime.combine(_parse_date(date_to, "date_to"), time.max, tz)
            payments = payments.filter(created_at__lte=end)
        return payments


class PaymentChannelStatusView(APIView):
    """Which payment channels are configured and approved (ILMDAS-64).

    Shows the provider and approval state of the local and international slots.
    Credentials are never part of the answer.
    """

    permission_classes = [IsAuthenticated, HasRole]
    required_roles = PAYMENT_STAFF_ROLES

    def get(self, request):
        return Response(
            [
                {
                    "slot": slot.slot,
                    "label": slot.label,
                    "provider": slot.provider,
                    "provider_label": slot.provider_label,
                    "configured": slot.configured,
                    "approved": slot.approved,
                    "enabled": slot.enabled,
                }
                for slot in channel_slots()
            ]
        )
