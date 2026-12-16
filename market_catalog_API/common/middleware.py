from collections.abc import Callable

from django.http import HttpRequest, HttpResponse
from django.utils import translation
from django.utils.cache import patch_vary_headers

from common.languages import request_language


class PreferredLanguageMiddleware:
    def __init__(
        self,
        get_response: Callable[[HttpRequest], HttpResponse],
    ) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        with translation.override(request_language(request)):
            request.LANGUAGE_CODE = translation.get_language()

            response = self.get_response(request)

            response.headers["Content-Language"] = (
                request.LANGUAGE_CODE
            )
            patch_vary_headers(
                response,
                ("Accept-Language", "Authorization", "Cookie"),
            )

            return response