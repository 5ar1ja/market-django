from django.urls import include, path
from rest_framework.routers import SimpleRouter

from apps.reviews.views import ReviewViewSet

router = SimpleRouter(trailing_slash=False)
router.register("reviews", ReviewViewSet, basename="review")

urlpatterns = [
    path("v1/", include(router.urls)),
]
