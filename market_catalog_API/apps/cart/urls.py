from rest_framework.routers import SimpleRouter

from apps.cart.views import CartViewSet

router = SimpleRouter()
router.register("",CartViewSet,basename="cart")

urlpatterns = router.urls