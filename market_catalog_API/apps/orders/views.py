from typing import Any

from django.db import transaction
from django.db.models import F, QuerySet
from django.shortcuts import get_object_or_404

from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.status import (
    HTTP_200_OK,
    HTTP_201_CREATED,
    HTTP_204_NO_CONTENT,
    HTTP_400_BAD_REQUEST,
)
from rest_framework.viewsets import ViewSet

from apps.orders.models import Order,OrderItem
from apps.orders.permissions import IsOrderItemOwnerOrStaff, IsOrderOwnerOrStaff
from apps.orders.serializers import (
    OrderCreateSerializer,
    OrderDetailSerializer,
    OrderItemCreateSerializer,
    OrderItemSerializer,
    OrderItemUpdateSerializer,
    OrderListSerializer,
    OrderUpdateSerializer,
)
from apps.orders.tasks import notify_staff_about_paid_order, send_order_status_email
from apps.products.models import Product


class OrderViewSet(ViewSet):
    permission_classes = (IsOrderOwnerOrStaff,)
    lookup_value_regex = r"\d+"

    def get_queryset(self, request: DRFRequest) -> QuerySet:
        orders: QuerySet = Order.objects.prefetch_related("items")
        if request.user.is_staff:
            return orders
        return orders.filter(user=request.user)

    def get_order(self, request: DRFRequest, pk: str) -> Order:
        order: Order = get_object_or_404(self.get_queryset(request), pk=pk)
        self.check_object_permissions(request, order)
        return order

    def list(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        orders: QuerySet = self.get_queryset(request)
        status_filter: str | None = request.query_params.get("status")
        if status_filter:
            orders = orders.filter(status=status_filter)
        serializer = OrderListSerializer(orders, many=True)
        return DRFResponse(serializer.data, status=HTTP_200_OK)

    def create(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        serializer = OrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order: Order = serializer.save(user=request.user)
        send_order_status_email.delay(order.id)
        return DRFResponse(OrderDetailSerializer(order).data, status=HTTP_201_CREATED)

    def retrieve(self, request: DRFRequest, pk: str, *args: Any, **kwargs: Any) -> DRFResponse:
        order: Order = self.get_order(request, pk)
        return DRFResponse(OrderDetailSerializer(order).data, status=HTTP_200_OK)

    def partial_update(self, request: DRFRequest, pk: str, *args: Any, **kwargs: Any) -> DRFResponse:
        order: Order = self.get_order(request, pk)
        serializer = OrderUpdateSerializer(order, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return DRFResponse(OrderDetailSerializer(order).data, status=HTTP_200_OK)

    def destroy(self, request: DRFRequest, pk: str, *args: Any, **kwargs: Any) -> DRFResponse:
        order: Order = self.get_order(request, pk)
        order.delete()
        return DRFResponse(status=HTTP_204_NO_CONTENT)

    @action(methods=("POST",), detail=True, url_path="pay")
    def pay(self, request: DRFRequest, pk: str, *args: Any, **kwargs: Any) -> DRFResponse:
        order: Order = self.get_order(request, pk)
        if order.status != Order.STATUS_CREATED:
            return DRFResponse(
                {"detail": "Only new order can be paid"},
                status=HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            for item in order.items.all():
                updated: int = Product.objects.filter(
                    id=item.product_id, stock__gte=item.quantity
                ).update(stock=F("stock") - item.quantity)
                if not updated:
                    raise ValidationError({"detail": f"Not enough stock for {item.product_title}"})

            order.status = Order.STATUS_PAID
            order.payment_status = True
            order.save(update_fields=["status", "payment_status", "updated_at"])

        send_order_status_email.delay(order.id)
        notify_staff_about_paid_order.delay(order.id)
        return DRFResponse(OrderDetailSerializer(order).data, status=HTTP_200_OK)

    @action(methods=("POST",), detail=True, url_path="cancel")
    def cancel(self, request: DRFRequest, pk: str, *args: Any, **kwargs: Any) -> DRFResponse:
        order: Order = self.get_order(request, pk)
        if order.status != Order.STATUS_CREATED:
            return DRFResponse(
                {"detail": "Only new order can be canceled"},
                status=HTTP_400_BAD_REQUEST,
            )
        order.status = Order.STATUS_CANCELED
        order.save(update_fields=["status", "updated_at"])

        send_order_status_email.delay(order.id)
        return DRFResponse(OrderDetailSerializer(order).data, status=HTTP_200_OK)


class OrderItemViewSet(ViewSet):
    permission_classes = (IsOrderItemOwnerOrStaff,)
    lookup_value_regex = r"\d+"

    def get_queryset(self, request: DRFRequest) -> QuerySet:
        items: QuerySet = OrderItem.objects.select_related("order")
        if request.user.is_staff:
            return items
        return items.filter(order__user=request.user)

    def get_item(self, request: DRFRequest, pk: str) -> OrderItem:
        item: OrderItem = get_object_or_404(self.get_queryset(request), pk=pk)
        self.check_object_permissions(request, item)
        return item

    def list(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        items: QuerySet = self.get_queryset(request)
        order_id: str | None = request.query_params.get("order")
        if order_id and order_id.isdigit():
            items = items.filter(order_id=order_id)
        serializer = OrderItemSerializer(items, many=True)
        return DRFResponse(serializer.data, status=HTTP_200_OK)

    def create(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        serializer = OrderItemCreateSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        item: OrderItem = serializer.save()
        item.order.recalculate_total()
        return DRFResponse(OrderItemSerializer(item).data, status=HTTP_201_CREATED)

    def retrieve(self, request: DRFRequest, pk: str, *args: Any, **kwargs: Any) -> DRFResponse:
        item: OrderItem = self.get_item(request, pk)
        return DRFResponse(OrderItemSerializer(item).data, status=HTTP_200_OK)

    def partial_update(self, request: DRFRequest, pk: str, *args: Any, **kwargs: Any) -> DRFResponse:
        item: OrderItem = self.get_item(request, pk)
        serializer = OrderItemUpdateSerializer(item, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        item.order.recalculate_total()
        return DRFResponse(OrderItemSerializer(item).data, status=HTTP_200_OK)

    def destroy(self, request: DRFRequest, pk: str, *args: Any, **kwargs: Any) -> DRFResponse:
        item: OrderItem = self.get_item(request, pk)
        order: Order = item.order
        item.delete()
        order.recalculate_total()
        return DRFResponse(status=HTTP_204_NO_CONTENT)
