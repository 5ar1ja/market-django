from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from apps.products.cache import invalidate_catalog
from apps.products.models import Brand, Category


@receiver(post_save, sender=Category)
@receiver(post_delete, sender=Category)
@receiver(post_save, sender=Brand)
@receiver(post_delete, sender=Brand)
def catalog_changed(
    sender,
    **kwargs,
) -> None:
    transaction.on_commit(invalidate_catalog)