from rest_framework.authentication import BasicAuthentication
from rest_framework.request import Request

from common.languages import activate_user_language


class PreferredLanguageBasicAuthentication(BasicAuthentication):
    def authenticate(self, request: Request):
        result = super().authenticate(request)

        if result is not None:
            activate_user_language(
                request._request,
                result[0],
            )

        return result