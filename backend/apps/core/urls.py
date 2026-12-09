"""Core URL routes."""

from django.conf import settings
from django.urls import path

from .dashboard import StaffDashboardView
from .views import (
    CatalogueIndexView,
    ErrorProbeView,
    HealthView,
    IiifStatusView,
    ObjectDetailView,
    ObjectUploadView,
    PresignedUploadView,
    SessionProbeView,
    ValidationProbeView,
)

urlpatterns = [
    path("dashboard/", StaffDashboardView.as_view(), name="staff-dashboard"),
    path("health/", HealthView.as_view(), name="health"),
    path("storage/objects/", ObjectUploadView.as_view(), name="storage-upload"),
    path("storage/presign/", PresignedUploadView.as_view(), name="storage-presign"),
    path("storage/objects/<int:object_id>/", ObjectDetailView.as_view(), name="storage-detail"),
    path("iiif/status/", IiifStatusView.as_view(), name="iiif-status"),
    path("search/catalogue-index/", CatalogueIndexView.as_view(), name="catalogue-index"),
]

if getattr(settings, "ENVIRONMENT", "") != "production":
    urlpatterns += [
        path("contract/validation/", ValidationProbeView.as_view(), name="contract-validation"),
        path("contract/session/", SessionProbeView.as_view(), name="contract-session"),
        path("contract/errors/", ErrorProbeView.as_view(), name="contract-errors"),
    ]
