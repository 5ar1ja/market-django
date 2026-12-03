from django.urls import include, path

from rest_framework.routers import DefaultRouter

from apps.orders.views import OrderItemViewSet,OrderViewSet

router = DefaultRouter(trailing_slash=False)
router.register(prefix="orders", viewset=OrderViewSet, basename="order")
router.register(prefix="order-items", viewset=OrderItemViewSet, basename="order-item")

urlpatterns = [
    path("v1/", include(router.urls)),
]
