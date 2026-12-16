from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.cart.models import Cart, CartItem

class CartItemSerializer(serializers.ModelSerializer):
    title=serializers.CharField(source="product.title", read_only=True)
    price=serializers.DecimalField(
        source="product.price", max_digits=10,decimal_places=2,read_only=True
    )
    quantity=serializers.IntegerField(min_value=1, default=1)

    class Meta:
        model=CartItem
        fields=("id","product","title","price","quantity")

    def validate(self,attrs):
        if self.instance:
            attrs.pop("product", None)
            product = self.instance.product
            quantity=attrs.get("quantity",self.instance.quantity)
        else:
            product=attrs["product"]
            quantity=attrs["quantity"]
            existing=self.context["cart"].items.filter(product=product).first()
            if existing:
                quantity += existing.quantity
        if not product.is_available:
            raise serializers.ValidationError({"product":_("This product is not available.")})
        if quantity>product.stock:
            raise serializers.ValidationError(
                {"quantity":_("Only %(n)s in stock.") % {"n": product.stock}}
            
            )
        return attrs
    def create(self, validated_data):
        item,created= CartItem.objects.get_or_create(
            cart=self.context["cart"],
            product=validated_data["product"],
            defaults={"quantity":validated_data["quantity"]},
        )
        if not created:
            item.quantity += validated_data["quantity"]
            item.save()
        return item

class CartSerializer(serializers.ModelSerializer):
    items=CartItemSerializer(many=True, read_only=True)
    total_items= serializers.IntegerField(source="get_total_items", read_only=True)
    total_price=serializers.DecimalField(
        source="get_total_price",max_digits=12,decimal_places=2,read_only=True
    )
    class Meta:
        model=Cart
        fields=("id","items","total_items","total_price", "updated_at")