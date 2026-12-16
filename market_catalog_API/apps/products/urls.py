from rest_framework.routers import SimpleRouter

from apps.products.views import (
    BrandViewSet,
    CategoryViewSet,
    ProductAttributeValueViewSet,
    ProductAttributeViewSet,
    ProductImageViewSet,
    ProductViewSet,
)

router = SimpleRouter(trailing_slash=False)

router.register(
    "categories",
    CategoryViewSet,
    basename="category",
)
router.register(
    "brands",
    BrandViewSet,
    basename="brand",
)
router.register(
    "products",
    ProductViewSet,
    basename="product",
)
router.register(
    "product-images",
    ProductImageViewSet,
    basename="product-image",
)
router.register(
    "product-attributes",
    ProductAttributeViewSet,
    basename="product-attribute",
)
router.register(
    "product-attribute-values",
    ProductAttributeValueViewSet,
    basename="product-attribute-value",
)

urlpatterns = router.urls