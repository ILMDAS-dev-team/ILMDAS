"""Catalogue routes (ILMDAS-37), served under /api/v1/catalogue/."""

from rest_framework.routers import SimpleRouter

from .views import ResourceViewSet

router = SimpleRouter()
router.register("resources", ResourceViewSet, basename="catalogue-resource")

urlpatterns = [
    *router.urls,
]
