from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import translation
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework.validators import UniqueTogetherValidator

from apps.products.models import (
    Brand,
    Category,
    Product,
    ProductAttribute,
    ProductAttributeValue,
    ProductImage,
)


class TranslatedSerializer(serializers.ModelSerializer):
    translated_fields: tuple[str, ...] = ()

    def get_fields(self) -> dict[str, serializers.Field]:
        fields = super().get_fields()

        for name in self.translated_fields:
            for code in ("ru", "kk"):
                fields[f"{name}_{code}"].write_only = True

        return fields

    def validate(
        self, 
        attrs: dict[str, Any]
    ) -> dict[str, Any]:
        attrs = super().validate(attrs)
        errors = {}

        for name in self.translated_fields:
            for code in ("ru", "kk"):
                key = f"{name}_{code}"
                value = attrs.get(
                    key,
                    getattr(self.instance, key, ""),
                )

                if not value or not value.strip():
                    errors[key] = _(
                    "Provide a translation for this field."
                )

        if errors:
            raise serializers.ValidationError(errors)

        return attrs

    def to_representation(
        self, 
        instance: Any,
    ) -> dict[str, Any]:
        data = super().to_representation(instance)
        code = translation.get_language()

        if code in ("ru", "kk"):
            for name in self.translated_fields:
                data[name] = (
                    getattr(instance, f"{name}_{code}")
                    or getattr(instance, name)
                ) 

        return data

class CategorySerializer(TranslatedSerializer):
    translated_fields = ("title",)

    class Meta:
        model = Category
        fields = (
            "id",
            "title",
            "title_ru",
            "title_kk",
            "slug",
            "parent",
            "is_active",
        )

    def validate_parent(
            self,
            parent: Category | None,
    ) -> Category | None:
        original_parent = parent
        visited = set()

        while parent is not None:
            if parent.pk in visited or (
                self.instance is not None
                and parent.pk == self.instance.pk 
            ):
                raise serializers.ValidationError(
                    _("A category cannot contain a cycle.")
                )

            visited.add(parent.pk)
            parent = parent.parent

        return original_parent


class BrandSerializer(TranslatedSerializer):
    translated_fields = ("name",)

    class Meta:
        model = Brand
        fields = (
            "id",
            "name",
            "name_ru",
            "name_kk",
            "slug",
            "logo",
        )


class ProductSerializer(TranslatedSerializer):
    translated_fields = ("title", "description")

    price = serializers.DecimalField(
        max_digits=Product.PRICE_MAX_DIGITS,
        decimal_places=Product.PRICE_DECIMAL_PLACES,
        min_value=Decimal(0),
    )
    old_price = serializers.DecimalField(
        max_digits=Product.PRICE_MAX_DIGITS,
        decimal_places=Product.PRICE_DECIMAL_PLACES,
        min_value=Decimal(0),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Product
        fields = (
            "id",
            "category",
            "brand",
            "title",
            "title_ru",
            "title_kk",
            "slug",
            "sku",
            "description",
            "description_ru",
            "description_kk",
            "price",
            "old_price",
            "stock",
            "is_available",
            "expires_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "created_at",
            "updated_at",
        )


class ProductAttributeSerializer(TranslatedSerializer):
    translated_fields = ("name",)

    class Meta:
        model = ProductAttribute
        fields = (
            "id",
            "name",
            "name_ru",
            "name_kk",
        )


class ProductAttributeValueSerializer(TranslatedSerializer):
    translated_fields = ("value",)

    class Meta:
        model = ProductAttributeValue
        fields = (
            "id",
            "product",
            "attribute",
            "value",
            "value_ru",
            "value_kk",
        )
        validators = [
            UniqueTogetherValidator(
                queryset=ProductAttributeValue.objects.all(),
                fields=("product", "attribute"),
                message=_(
                    "This product already has a value "
                    "for this attribute."
                ),
            )
        ]


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = (
            "id",
            "product",
            "image",
            "is_main",
            "order",
        )

        def save(self, **kwargs: Any) -> ProductImage:
            product = self.validated_data.get(
                "product",
                getattr(self.instance, "product", None),
            )

            with transaction.atomic():
                Product.objects.select_for_update().get(
                    pk=product.pk
                )
                is_main = self.validated.get(
                    "is_main",
                    getattr(self.instance, "is_main", False),
                )

                if is_main:
                    others = ProductImage.objects.filter(
                        product=product
                    )
                    if self.instance is not None:
                        others = others.exclude(
                            pk=self.instance.pk
                        )
                    others.update(is_main=False)

                return super().save(**kwargs)


class StockAdjustmentSerializer(serializers.Serializer):
    delta = serializers.IntegerField()

    def validate_delta(self, value: int) -> int:
        if value == 0:
            raise serializers.ValidationError(
                _("Stock adjustment cannot be zero.")
            )
        return value