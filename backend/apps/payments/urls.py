"""Payment routes (ILMDAS-66), served under /api/v1/payments/."""

from django.urls import path

from .views import StaffPaymentListView

urlpatterns = [
    path("manage/payments/", StaffPaymentListView.as_view(), name="payment-staff-list"),
]
