from django.utils.translation import gettext_lazy as _
from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.cart.models import CartItem
from apps.cart.services import is_owner

class IsCartOwner(BasePermission):
    message= _("You can only manage your own cart.")

    def has_permission(self,request,view):
        return hasattr(request,"session")
    def has_object_permission(self,request,view,obj):
        if isinstance(obj,CartItem):
            cart=obj.cart
        else:
            cart=obj
        if is_owner(request,cart):
            return True
        return request.user.is_staff and request.method in SAFE_METHODS


class CanReceiveCartEmail(BasePermission):
    message = _("Sign in with an email address to receive your cart by email.")

    def has_permission(self,request,view):
        return request.user.is_authenticated and bool(request.user.email)

    def has_object_permission(self,request,view,obj):
        return obj.user_id == request.user.id