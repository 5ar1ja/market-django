from datetime import timedelta

from celery import shared_task
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.cart.models import Cart,CartItem

@shared_task
def send_cart_email(cart_id):
    cart=Cart.objects.select_related("user").prefetch_related("items__product").get(pk=cart_id)
    lines=[]
    for item in cart.items.all():
        lines.append(f"{item.product.title} x {item.quantity} = {item.product.price * item.quantity}")
    lines.append(_("Total: %(total)s") % {"total":cart.get_total_price()})
    send_mail(_("Your cart"), "\n".join(lines), None, [cart.user.email])


@shared_task
def merge_guest_cart(guest_cart_id, user_cart_id):
    guest_cart= Cart.objects.filter(pk=guest_cart_id,user=None).first()
    if guest_cart is None:
        return
    with transaction.atomic():
        for guest_item in guest_cart.items.select_related("product"):
            product = guest_item.product
            if not product.is_available or product.stock == 0:
                continue
            item,created=CartItem.objects.get_or_create(
                cart_id=user_cart_id,product=product,defaults={"quantity": 0}
            )
            item.quantity = min(item.quantity + guest_item.quantity,product.stock)
            item.save()
        guest_cart.delete()


@shared_task
def cleanup_abandoned_guest_carts(days=7):
    old_carts=Cart.objects.filter(user=None,updated_at__lt=timezone.now()-timedelta(days=days))
    count=old_carts.count()
    old_carts.delete()
    return count