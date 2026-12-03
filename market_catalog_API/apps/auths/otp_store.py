import hashlib
import hmac
import time
from functools import lru_cache

import redis
from django.conf import settings


OTP_KEY_PREFIX = "market_catalog:otp:"
OTP_EXPIRY_INDEX = "market_catalog:otp:expiry:index"


@lru_cache(maxsize=1)
def _redis_client() -> redis.Redis:
    return redis.Redis.from_url(settings.REDIS_OTP_URL, decode_responses=True)


def _otp_key(subject: str) -> str:
    subject_hash = hashlib.sha256(subject.encode("utf-8")).hexdigest()
    return f"{OTP_KEY_PREFIX}{subject_hash}"


def _code_digest(subject: str, code: str) -> str:
    payload = f"{subject}:{code}".encode("utf-8")
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def store_otp(subject: str, code: str, ttl_seconds: int = 600) -> None:
    if ttl_seconds <= 0:
        raise ValueError("ttl_seconds must be greater than zero")

    key = _otp_key(subject)
    expires_at = int(time.time()) + ttl_seconds
    with _redis_client().pipeline(transaction=True) as pipeline:
        pipeline.set(key, _code_digest(subject, code), ex=ttl_seconds)
        pipeline.zadd(OTP_EXPIRY_INDEX, {key: expires_at})
        pipeline.execute()


def verify_otp(subject: str, code: str) -> bool:
    key = _otp_key(subject)
    client = _redis_client()
    with client.pipeline() as pipeline:
        while True:
            try:
                pipeline.watch(key)
                stored_code = pipeline.get(key)
                if stored_code is None or not hmac.compare_digest(
                    _code_digest(subject, code), stored_code
                ):
                    pipeline.unwatch()
                    return False

                pipeline.multi()
                pipeline.delete(key)
                pipeline.zrem(OTP_EXPIRY_INDEX, key)
                pipeline.execute()
                return True
            except redis.WatchError:
                continue


def delete_otp(subject: str) -> None:
    key = _otp_key(subject)
    with _redis_client().pipeline(transaction=True) as pipeline:
        pipeline.delete(key)
        pipeline.zrem(OTP_EXPIRY_INDEX, key)
        pipeline.execute()


def cleanup_expired_otp_entries() -> int:
    now = int(time.time())
    cleanup_script = """
    local expired = redis.call('ZRANGEBYSCORE', KEYS[1], '-inf', ARGV[1])
    for _, otp_key in ipairs(expired) do
        redis.call('DEL', otp_key)
        redis.call('ZREM', KEYS[1], otp_key)
    end
    return #expired
    """
    return int(_redis_client().eval(cleanup_script, 1, OTP_EXPIRY_INDEX, now))
