from django.core.cache import cache
from django.db import transaction
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver

from apps.auths.models import CustomUser
from common.languages import language_key, LANGUAGE_CACHE_SECONDS


@receiver(post_save, sender=CustomUser)
def refresh_language(
    sender,
    instance: CustomUser,
    **kwargs,
) -> None:
    key = language_key(instance.pk)
    value = instance.preferred_language

    transaction.on_commit(
        lambda: cache.set(
            key,
            value,
            LANGUAGE_CACHE_SECONDS,
        ),
        robust=True,
    )


@receiver(post_delete, sender=CustomUser)
def remove_language(
    sender,
    instance: CustomUser,
    **kwargs,
) -> None:
    key = language_key(instance.pk)

    transaction.on_commit(
        lambda: cache.delete(key),
        robust=True,
    )