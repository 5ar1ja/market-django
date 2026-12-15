from collections import defaultdict

from celery import shared_task
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from apps.products.api_constants import LOW_STOCK_THRESHOLD
from apps.products.cache import invalidate_catalog
from apps.products.models import Product


@shared_task(ignore_result=True)
def notify_low_stock(product_id: int) -> None:
    with transaction.atomic():
        product = (
            Product.objects.select_for_update()
            .filter(pk=product_id)
            .first()
        )

        if (
            product is None
            or product.stock > LOW_STOCK_THRESHOLD
            or product.low_stock_notified
        ):
            return

        recipients = defaultdict(list)

        for language, email in (
            get_user_model()
            .objects.filter(
                is_active=True,
                is_staff=True,
            )
            .values_list(
                "preferred_language",
                "email",
            )
        ):
            recipients[language].append(email)

        if not recipients:
            return

        for language, emails in recipients.items():
            with translation.override(language):
                title = (
                    getattr(
                        product,
                        f"title_{language}",
                        "",
                    )
                    or product.title
                )

                subject = _("Low stock: %(title)s") % {
                    "title": title,
                }

                message = _(
                    "Product: %(title)s\n"
                    "SKU: %(sku)s\n"
                    "Stock remaining: %(stock)s"
                ) % {
                    "title": title,
                    "sku": product.sku,
                    "stock": product.stock,
                }

                send_mail(
                    subject,
                    message,
                    settings.DEFAULT_FROM_EMAIL,
                    emails,
                )

        product.low_stock_notified = True
        product.save(
            update_fields=("low_stock_notified",)
        )

@shared_task(ignore_result=True)
def expire_products() -> int:
    now = timezone.now()

    count = Product.objects.filter(
        is_available=True,
        expires_at__lte=now,
    ).update(
        is_available=False,
        updated_at=now,
    )

    if count:
        invalidate_catalog()

    return count