from collections.abc import Callable
from functools import lru_cache, wraps
from math import ceil
from typing import Any, Literal

from django.conf import settings
from redis import Redis
from rest_framework.exceptions import NotAuthenticated, Throttled
from rest_framework.request import Request
from rest_framework.response import Response

Scope = Literal["user", "ip", "user_or_ip"]

COUNTER_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('PEXPIRE', KEYS[1], ARGV[1])
end
return {count, redis.call('PTTL', KEYS[1])}
"""


@lru_cache(maxsize=1)
def redis_connection() -> Redis:
    return Redis.from_url(settings.MARKET_REDIS_URL)

def rate_limit(*, scope: Scope, limit: int, period: int) -> Callable:
    if (
        scope not in ("user", "ip", "user_or_ip")
        or limit < 1
        or period not in (1, 60)
    ):
        raise ValueError(
            "Use a supported scope, positive limit and period 1 to 60."
            )

    def decorator(function: Callable) -> Callable:
        @wraps(function)
        def wrapper(
            self: Any,
            request: Request,
            *args: Any,
            **kwargs: Any,
        ) -> Response:
            authenticated = request.user.is_authenticated

            if scope == "user" and not authenticated:
                raise NotAuthenticated()

            if scope == "user" or (
                scope == "user_or_ip" and authenticated
            ):
                identity = f"user:{request.user.pk}"
            else:
                identity = (
                    f"ip:{request.META.get('REMOTE_ADDR', 'unknown')}"
                )

            key = (
                f"market:rate:{self.basename}:"
                f"{function.__name__}:{identity}"
            )
            count, remining = redis_connection().eval(
                COUNTER_SCRIPT,
                1,
                key,
                period * 1000,
            )

            if count > limit:
                raise Throttled(
                    wait=max(1, ceil(remining / 1000))
                )

            return function(self, request, *args, **kwargs)

        return wrapper

    return decorator