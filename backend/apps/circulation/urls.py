"""Circulation routes, served under /api/v1/circulation/."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import (
    ActiveLoanListView,
    BorrowingRequestViewSet,
    BulkPhysicalItemLabelView,
    CirculationDashboardView,
    FineViewSet,
    IdentifyPhysicalItemView,
    LoanViewSet,
    MemberCirculationView,
    PhysicalItemLabelView,
    PhysicalItemQRCodeView,
    PhysicalItemViewSet,
    ReturnConfirmView,
    ReturnHistoryView,
    ReturnPreviewView,
)

router = SimpleRouter()
router.register("items", PhysicalItemViewSet, basename="circulation-item")
router.register("requests", BorrowingRequestViewSet, basename="circulation-request")
router.register("loans", LoanViewSet, basename="circulation-loan")
router.register("fines", FineViewSet, basename="circulation-fine")

urlpatterns = [
    # Explicit item routes come before the router's item detail pattern.
    path("items/identify/", IdentifyPhysicalItemView.as_view(), name="circulation-identify"),
    path(
        "items/labels.pdf",
        BulkPhysicalItemLabelView.as_view(),
        name="circulation-item-labels",
    ),
    path(
        "items/<int:pk>/qr.png",
        PhysicalItemQRCodeView.as_view(output_format="png"),
        name="circulation-item-qr-png",
    ),
    path(
        "items/<int:pk>/qr.svg",
        PhysicalItemQRCodeView.as_view(output_format="svg"),
        name="circulation-item-qr-svg",
    ),
    path(
        "items/<int:pk>/label.pdf",
        PhysicalItemLabelView.as_view(),
        name="circulation-item-label",
    ),
    path("loans/active/", ActiveLoanListView.as_view(), name="circulation-active-loans"),
    path("returns/preview/", ReturnPreviewView.as_view(), name="circulation-return-preview"),
    path("returns/confirm/", ReturnConfirmView.as_view(), name="circulation-return"),
    path("returns/history/", ReturnHistoryView.as_view(), name="circulation-return-history"),
    path("dashboard/", CirculationDashboardView.as_view(), name="circulation-dashboard"),
    path("me/", MemberCirculationView.as_view(), name="circulation-me"),
    *router.urls,
]
