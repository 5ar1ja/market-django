from django.utils.functional import cached_property
from django.utils.translation import gettext_lazy as _
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.cart.models import Cart
from apps.cart.permissions import CanReceiveCartEmail, IsCartOwner
from apps.cart.serializers import CartItemSerializer, CartSerializer
from apps.cart.services import get_cart
from apps.cart.tasks import send_cart_email

class CartViewSet(viewsets.ModelViewSet):
    serializer_class=CartItemSerializer
    permission_classes = (IsCartOwner,)

    @cached_property
    def cart(self):
        return get_cart(self.request)
    def get_queryset(self):
        return self.cart.items.select_related("product","cart")

    def get_serializer_context(self):
        context=super().get_serializer_context()
        context["cart"]=self.cart
        return context

    def list(self, request):
        cart= Cart.objects.prefetch_related("items__product").get(pk=self.cart.pk)
        return Response(CartSerializer(cart).data)

    @action(detail=False,methods=["delete"])
    def clear(self,request):
        self.cart.items.all().delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False,methods=["post"],url_path="send-email",
            permission_classes=[CanReceiveCartEmail])
    def send_email(self,request):
        self.check_object_permissions(request,self.cart)
        if not self.cart.items.exists():
            return Response({"detail": _("Your cart is empty.")}, status=status.HTTP_400_BAD_REQUEST)
        send_cart_email.delay(self.cart.id)
        return Response(status=status.HTTP_202_ACCEPTED)