"""Catalogue routes (ILMDAS-37), served under /api/v1/catalogue/."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import PublicCatalogueViewSet, ResourceAccessView, ResourceViewSet

router = SimpleRouter()
router.register("resources", ResourceViewSet, basename="catalogue-resource")
# Open to everyone: browse and search published records (ILMDAS-41).
router.register("items", PublicCatalogueViewSet, basename="catalogue-item")

urlpatterns = [
    # Open to everyone: can this account read the resource (ILMDAS-547)?
    path("resources/<int:pk>/access/", ResourceAccessView.as_view(), name="catalogue-access"),
    *router.urls,
]
