"""Catalogue routes (ILMDAS-37), served under /api/v1/catalogue/."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import PublicResourceViewSet, ResourceAccessView, ResourceViewSet

router = SimpleRouter()
router.register("resources", ResourceViewSet, basename="catalogue-resource")
router.register("public/resources", PublicResourceViewSet, basename="catalogue-public-resource")

urlpatterns = [
    # Open to everyone: can this account read the resource (ILMDAS-547)?
    path("resources/<int:pk>/access/", ResourceAccessView.as_view(), name="catalogue-access"),
    *router.urls,
]
