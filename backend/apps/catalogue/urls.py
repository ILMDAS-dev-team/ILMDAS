"""Catalogue routes (ILMDAS-37), served under /api/v1/catalogue/."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import (
    PublicCatalogueViewSet,
    PublicOptionsView,
    ResourceAccessView,
    ResourceCategoryManageViewSet,
    ResourceTypeManageViewSet,
    ResourceViewSet,
)

router = SimpleRouter()
router.register("resources", ResourceViewSet, basename="catalogue-resource")
# Open to everyone: browse and search published records (ILMDAS-41).
router.register("items", PublicCatalogueViewSet, basename="catalogue-item")
router.register("manage/types", ResourceTypeManageViewSet, basename="catalogue-type-manage")
router.register(
    "manage/categories", ResourceCategoryManageViewSet, basename="catalogue-category-manage"
)

urlpatterns = [
    # Open to everyone: can this account read the resource (ILMDAS-547)?
    path("resources/<int:pk>/access/", ResourceAccessView.as_view(), name="catalogue-access"),
    path("options/", PublicOptionsView.as_view(), name="catalogue-options"),
    *router.urls,
]
