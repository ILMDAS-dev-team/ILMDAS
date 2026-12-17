"""Payment routes (ILMDAS-66), served under /api/v1/payments/."""

from django.urls import path

from .views import PaymentChannelStatusView, StaffPaymentListView

urlpatterns = [
    path("manage/payments/", StaffPaymentListView.as_view(), name="payment-staff-list"),
    path("manage/channels/", PaymentChannelStatusView.as_view(), name="payment-channel-status"),
]
