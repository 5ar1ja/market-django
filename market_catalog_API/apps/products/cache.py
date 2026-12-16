from django.core.cache import cache

from common.languages import LANGUAGE_CODES


def catalog_key(
        resorce: str,
        staff: bool,
        language: str,
) -> str:
    return (
        f"market:catalog_{resorce}:"
        f"{int(staff)}:{language}"
    )


def invalidate_catalog() -> None:
    cache.delete_many(
        [
            catalog_key(resource, staff, language)
            for resource in ("categories", "brands")
            for staff in (True, False)
            for language in LANGUAGE_CODES
        ]
    )