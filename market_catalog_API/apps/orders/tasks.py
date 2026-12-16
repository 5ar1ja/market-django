from datetime import timedelta

from celery import shared_task

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import  send_mail
from django.utils import timezone

from apps.orders.constants import ORDER_PAYMENT_TIMEOUT_MINUTES
from apps.orders.models import Order

@shared_task(name="send_order_status_email")
def send_order_status_email(order_id: int) -> None:
    order: Order | None = Order.objects.filter(id=order_id).first()
    if order is None:
        return

    send_mail(
        subject=f"Order #{order.id}: {order.get_status_display()}",
        message=(
            f"Hello, {order.first_name}!\n\n"
            f"Status of your order #{order.id}: {order.get_status_display()}.\n"
            f"Total: {order.total_amount}"
          ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[order.email],
    )

@shared_task(name="notify_staff_about_paid_order")
def notify_staff_about_paid_order(order_id:int) -> None:
    order: Order | None = (
        Order.objects.prefetch_related("items").filter(id=order_id).first()
    )
    if order is None:
        return
    staff_emails: list[str] = list(
        get_user_model().objects.filter(is_staff=True, is_active=True).values_list("email", flat=True)
    )
    if not staff_emails:
        return
    lines: list[str] = [f"- {item.product_title} x {item.quantity}" for item in order.items.all()]
    send_mail(
        subject=f"Order #{order.id} is paid",
        message=(
            f"Deliver to: {order.delivery_address}\n"
            f"Phone: {order.phone}\n\n" + "\n".join(lines)
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=staff_emails,
    )


@shared_task(name="cancel_unpaid_orders")
def cancel_unpaid_orders() -> int:
    deadline = timezone.now() - timedelta(minutes=ORDER_PAYMENT_TIMEOUT_MINUTES)
    order_ids: list[int] = list(
        Order.objects.filter(status=Order.STATUS_CREATED, created_at__lt=deadline).values_list("id", flat=True)
    )

    Order.objects.filter(id__in=order_ids).update(
        status=Order.STATUS_CANCELED,
        updated_at=timezone.now(),
    )
    for order_id in order_ids:
        send_order_status_email.delay(order_id)

    return len(order_ids)
