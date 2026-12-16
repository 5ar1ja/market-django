from typing import Any

from  rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request as DRFRequest

from apps.orders.models import Order,OrderItem

class IsOrderOwnerOrStaff(BasePermission):
    message="Permission denied! You don't own this order."

    def has_permission(self, request: DRFRequest, view: Any) -> bool:
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request: DRFRequest, view:Any, obj: Order)-> bool:
        if request.user.is_staff:
            return True
        if obj.user_id != request.user.id:
            return False
        if request.method in SAFE_METHODS:
            return True
        return obj.status == Order.STATUS_CREATED

class IsOrderItemOwnerOrStaff(IsOrderOwnerOrStaff):
    def has_object_permission(self, request: DRFRequest, view:Any, obj: OrderItem) -> bool:
        return super().has_object_permission(request, view, obj.order)