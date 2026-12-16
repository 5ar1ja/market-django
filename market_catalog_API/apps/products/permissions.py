from django.contrib.auth.models import AbstractBaseUser, AnonymousUser
from django.db.models import Model
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.products.models import (
    Category,
    Product,
    ProductAttributeValue,
    ProductImage,
)


def is_catalog_staff(
    user: AbstractBaseUser | AnonymousUser,
) -> bool:
    return bool(
        user.is_authenticated
        and user.is_active
        and user.is_staff
    )


def visible_product(product: Product) -> bool:
    return bool(
        product.is_available
        and product.category.is_active
        and (
            product.expires_at is None
            or product.expires_at > timezone.now()
        )
    )


class CatalogPermission(BasePermission):
    message = _(
        "Only catalog staff can change catalog data."
    )

    def has_permission(
        self,
        request: Request,
        view: APIView,
    ) -> bool:
        return (
            request.method in SAFE_METHODS
            or is_catalog_staff(request.user)
        )

    def has_object_permission(
        self,
        request: Request,
        view: APIView,
        obj: Model,
    ) -> bool:
        if is_catalog_staff(request.user):
            return True

        if request.method not in SAFE_METHODS:
            return False

        if isinstance(obj, Category):
            return obj.is_active

        if isinstance(obj, Product):
            return visible_product(obj)

        if isinstance(
            obj,
            (ProductImage, ProductAttributeValue),
        ):
            return visible_product(obj.product)

        return True