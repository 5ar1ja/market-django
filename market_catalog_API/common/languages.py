from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.cache import cache
from django.http import HttpRequest
from django.utils import translation
from django.utils.translation import get_supported_language_variant

if TYPE_CHECKING:
    from apps.auths.models import CustomUser


LANGUAGES = (
    ("en", "English"),
    ("ru", "Русский"),
    ("kk", "Қазақша"),
)

LANGUAGE_CODES = tuple(code for code, _ in LANGUAGES)
LANGUAGE_CACHE_SECONDS = 900


def language_key(user_id: int) -> str:
    return f"market:user-language:{user_id}"


def activate_user_language(
    request: HttpRequest,
    user: CustomUser,
) -> str:
    code = cache.get(language_key(user.pk))

    if code not in LANGUAGE_CODES:
        code = user.preferred_language
        cache.set(
            language_key(user.pk),
            code,
            LANGUAGE_CACHE_SECONDS,
        )

    translation.activate(code)
    request.LANGUAGE_CODE = code
    return code


def request_language(request: HttpRequest) -> str:
    if request.user.is_authenticated:
        return activate_user_language(request, request.user)

    for value in request.headers.get("Accept-Language", "").split(","):
        candidate = value.split(";", 1)[0].strip().lower()

        if not candidate:
            continue

        try:
            return get_supported_language_variant(candidate)
        except LookupError:
            continue

    return "en"