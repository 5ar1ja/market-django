from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Model, Q, QuerySet
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404
from django.utils import timezone, translation
from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import ModelSerializer
from rest_framework.viewsets import ViewSet

from apps.products.api_constants import (
    CATALOG_CACHE_SECONDS,
    MAX_DATABASE_ID,
    PAGE_SIZE,
    READ_REQUESTS_PER_MINUTE,
    WRITE_REQUESTS_PER_MINUTE,
    LOW_STOCK_THRESHOLD,
)
from apps.products.cache import catalog_key
from apps.products.models import (
    Brand,
    Category,
    Product,
    ProductAttribute,
    ProductAttributeValue,
    ProductImage,
)
from apps.products.permissions import CatalogPermission, is_catalog_staff
from apps.products.serializers import (
    BrandSerializer,
    CategorySerializer,
    ProductAttributeSerializer,
    ProductAttributeValueSerializer,
    ProductImageSerializer,
    ProductSerializer,
    StockAdjustmentSerializer,
)
from common.rate_limits import rate_limit


class CatalogConflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = _(
        "This change conflicts with related catalog data."
    )


class CatalogPagination(PageNumberPagination):
    page_size = PAGE_SIZE


class CatalogViewSet(ViewSet):
    permission_classes = (CatalogPermission,)
    model = None
    serializer_class = None
    translated_resource = ""
    cache_list = False

    def get_queryset(self) -> QuerySet:
        queryset = self.model.objects.all().order_by("pk")

        if is_catalog_staff(self.request.user):
            return queryset

        if self.model is Category:
            return queryset.filter(is_active=True)

        if self.model in (
            Product,
            ProductImage,
            ProductAttributeValue,
        ):
            prefix = "" if self.model is Product else "product__"

            return queryset.filter(
                **{
                    f"{prefix}is_available": True,
                    f"{prefix}category__is_active": True,
                }
            ).filter(
                Q(**{f"{prefix}expires_at__isnull": True})
                | Q(**{f"{prefix}expires_at__gt": timezone.now()})
            )

        return queryset

    def get_object(self, pk: str | None) -> Model:
        try:
            number = int(pk)
        except (TypeError, ValueError):
            raise NotFound() from None

        if not 0 < number <= MAX_DATABASE_ID:
            raise NotFound()

        obj = get_object_or_404(
            self.get_queryset(),
            pk=number,
        )
        self.check_object_permissions(self.request, obj)
        return obj

    def serializer(self, *args, **kwargs) -> ModelSerializer:
        return self.serializer_class(
            *args,
            context={"request": self.request},
            **kwargs,
        )

    def save_serializer(
        self,
        serializer: ModelSerializer,
    ) -> Model:
        return serializer.save()

    @rate_limit(
        scope="user_or_ip",
        limit=READ_REQUESTS_PER_MINUTE,
        period=60,
    )
    def list(self, request: Request) -> Response:
        paginator = CatalogPagination()

        if self.cache_list:
            key = catalog_key(
                self.translated_resource,
                is_catalog_staff(request.user),
                translation.get_language(),
            )
            data = cache.get(key)

            if data is None:
                data = list(
                    self.serializer(
                        self.get_queryset(),
                        many=True,
                    ).data
                )
                cache.set(
                    key,
                    data,
                    CATALOG_CACHE_SECONDS,
                )

            page = paginator.paginate_queryset(
                data,
                request,
                view=self,
            )
            return paginator.get_paginated_response(page)

        page = paginator.paginate_queryset(
            self.get_queryset(),
            request,
            view=self,
        )
        data = self.serializer(page, many=True).data
        return paginator.get_paginated_response(data)

    @rate_limit(
        scope="user_or_ip",
        limit=READ_REQUESTS_PER_MINUTE,
        period=60,
    )
    def retrieve(
        self,
        request: Request,
        pk: str | None = None,
    ) -> Response:
        obj = self.get_object(pk)
        return Response(self.serializer(obj).data)

    @rate_limit(
        scope="user",
        limit=WRITE_REQUESTS_PER_MINUTE,
        period=60,
    )
    def create(self, request: Request) -> Response:
        serializer = self.serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            with transaction.atomic():
                obj = self.save_serializer(serializer)
        except IntegrityError:
            raise CatalogConflict() from None

        return Response(
            self.serializer(obj).data,
            status=status.HTTP_201_CREATED,
        )

    def update_object(
        self,
        request: Request,
        pk: str | None,
        partial: bool,
    ) -> Response:
        serializer = self.serializer(
            self.get_object(pk),
            data=request.data,
            partial=partial,
        )
        serializer.is_valid(raise_exception=True)

        try:
            with transaction.atomic():
                obj = self.save_serializer(serializer)
        except IntegrityError:
            raise CatalogConflict() from None

        return Response(self.serializer(obj).data)

    @rate_limit(
        scope="user",
        limit=WRITE_REQUESTS_PER_MINUTE,
        period=60,
    )
    def update(
        self,
        request: Request,
        pk: str | None = None,
    ) -> Response:
        return self.update_object(
            request,
            pk,
            partial=False,
        )

    @rate_limit(
        scope="user",
        limit=WRITE_REQUESTS_PER_MINUTE,
        period=60,
    )
    def partial_update(
        self,
        request: Request,
        pk: str | None = None,
    ) -> Response:
        return self.update_object(
            request,
            pk,
            partial=True,
        )

    @rate_limit(
        scope="user",
        limit=WRITE_REQUESTS_PER_MINUTE,
        period=60,
    )
    def destroy(
        self,
        request: Request,
        pk: str | None = None,
    ) -> Response:
        obj = self.get_object(pk)

        try:
            obj.delete()
        except ProtectedError:
            raise CatalogConflict() from None

        return Response(
            status=status.HTTP_204_NO_CONTENT
        )


class CategoryViewSet(CatalogViewSet):
    model = Category
    serializer_class = CategorySerializer
    translated_resource = "categories"
    cache_list = True


class BrandViewSet(CatalogViewSet):
    model = Brand
    serializer_class = BrandSerializer
    translated_resource = "brands"
    cache_list = True


class ProductViewSet(CatalogViewSet):
    model = Product
    serializer_class = ProductSerializer

    def save_serializer(
        self, 
        serializer: ModelSerializer,
    ) -> Product:
        from apps.products.tasks import notify_low_stock

        product = serializer.save()

        if product.stock > LOW_STOCK_THRESHOLD:
            Product.objects.filter(
                pk=product.pk
            ).update(
                low_stock_notified=False
            )
        else:
            product_id = product.pk
            transaction.on_commit(
                lambda: notify_low_stock.delay(product_id)
            )

        return product


    @action(
        detail=True,
        methods=("post",),
        url_path="adjust-stock",
    )
    @rate_limit(
        scope="user",
        limit=WRITE_REQUESTS_PER_MINUTE,
        period=60,
    )
    def adjust_stock(
        self,
        request: Request,
        pk: str | None = None,
    ) -> Response:
        obj = self.get_object(pk)

        change = StockAdjustmentSerializer(
            data=request.data
        )
        change.is_valid(raise_exception=True)

        with transaction.atomic():
            locked = Product.objects.select_for_update().get(
                pk=obj.pk
            )
            stock = (
                locked.stock
                + change.validated_data["delta"]
            )

            if stock < 0:
                raise ValidationError(
                    {
                        "delta": _(
                            "Stock cannot become negative."
                        )
                    }
                )

            serializer = self.serializer(
                locked,
                data={"stock": stock},
                partial=True,
            )
            serializer.is_valid(raise_exception=True)
            product = self.save_serializer(serializer)

        return Response(self.serializer(product).data)


class ProductImageViewSet(CatalogViewSet):
    model = ProductImage
    serializer_class = ProductImageSerializer

    @action(
        detail=True,
        methods=("post",),
        url_path="set-main",
    )
    @rate_limit(
        scope="user",
        limit=WRITE_REQUESTS_PER_MINUTE,
        period=60,
    )
    def set_main(
        self,
        request: Request,
        pk: str | None = None,
    ) -> Response:
        obj = self.get_object(pk)

        serializer = self.serializer(
            obj,
            data={"is_main": True},
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(serializer.data)


class ProductAttributeViewSet(CatalogViewSet):
    model = ProductAttribute
    serializer_class = ProductAttributeSerializer


class ProductAttributeValueViewSet(CatalogViewSet):
    model = ProductAttributeValue
    serializer_class = ProductAttributeValueSerializer