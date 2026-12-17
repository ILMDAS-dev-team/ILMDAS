"""Payment routes (ILMDAS-63, 64, 66), served under /api/v1/payments/."""

from django.urls import path

from .views import PaymentChannelStatusView, StaffPaymentListView, StartPaymentView

urlpatterns = [
    path("", StartPaymentView.as_view(), name="payment-start"),
    path("manage/payments/", StaffPaymentListView.as_view(), name="payment-staff-list"),
    path("manage/channels/", PaymentChannelStatusView.as_view(), name="payment-channel-status"),
]
