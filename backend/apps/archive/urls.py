"""Archive routes (Module 6, ILMDAS-8), served under /api/v1/archive/."""

from rest_framework.routers import SimpleRouter

from .views import DigitalObjectViewSet

router = SimpleRouter()
router.register("objects", DigitalObjectViewSet, basename="archive-object")

urlpatterns = router.urls
