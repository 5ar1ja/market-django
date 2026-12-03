from typing import Any

from django.db import transaction
from rest_framework.serializers import (
    DecimalField,
ModelSerializer,
ValidationError,
)

from apps.orders.models import Order,OrderItem
from apps.products.models import Product

class OrderItemSerializer(ModelSerializer):

    cost = DecimalField(
        source="get_cost",
        max_digits=Order.PRICE_MAX_DIGITS,
        decimal_places=Order.PRICE_DECIMAL_PLACES,
        read_only=True,
    )
    class Meta:
        model = OrderItem
        fields = (
            "id",
            "order",
            "product",
            "product_title",
            "product_sku",
            "price",
            "quantity",
            "cost",
        )

class OrderItemInputSerializer(ModelSerializer):
    class Meta:
        model = OrderItem
        fields = ("product", "quantity")
        extra_kwargs = {
            "product" :{ "required": True, "allow_null": False},
            "quantity" : {"min_value" :1},
        }
    def validate_product(self, product: Product) -> Product:
        if not product.is_available:
            raise ValidationError("this ptoduct out off stock")
        return product

class OrderItemCreateSerializer(OrderItemInputSerializer):
    class Meta(OrderItemInputSerializer.Meta):
        fields = ("product", "quantity", "order")

    def validate_order(self, order:Order) -> Order:
        user=self.context["request"].user
        if order.user_id != user.id and not user.is_staff:
            raise ValidationError("you can't add items to this order")
        if order.status != Order.STATUS_CREATED:
            raise ValidationError("Ypi can change on;y an unpaid order")
        return order

class OrderItemUpdateSerializer(ModelSerializer):
    class Meta:
        model = OrderItem
        fields = ("quantity",)
        extra_kwargs = {"quantity": {"min_value": 1}}



class OrderListSerializer(ModelSerializer):
    class Meta:
        model = Order
        fields = (
            "id",
            "status",
            "total_amount",
            "payment_status",
            "created_at",
        )

class OrderDetailSerializer(OrderListSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    class Meta(OrderListSerializer.Meta):
        fields = OrderListSerializer.Meta.fields + (
            "user",
            "first_name",
            "last_name",
            "email",
            "phone",
            "delivery_address",
            "updated_at",
            "items"
        )

class OrderCreateSerializer(ModelSerializer):
    items = OrderItemInputSerializer(many=True)

    class Meta:
        model = Order
        fields = (
            "first_name",
            "last_name",
            "email",
            "phone",
            "delivery_address",
            "items",
        )
    def validate_items(self, items: list[dict[str,Any]]) -> list[dict[str,Any]]:
        if not items:
            raise ValidationError("you must add at least one item")
        return items

    @transaction.atomic
    def create(self, validated_data: dict[str, Any]) -> Order:
        items: list[dict[str,Any]] = validated_data.pop("items")
        order: Order= Order.objects.create(**validated_data)
        for item in  items:
            OrderItem.objects.create(order=order, **item)
        order.recalculate_total()
        return order

class OrderUpdateSerializer(ModelSerializer):
    class Meta:
        model = Order
        fields = (
            "first_name",
            "last_name",
            "email",
            "phone",
            "delivery_address",
        )