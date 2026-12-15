from decouple import config

SECRET_KEY = config("SECRET_KEY", cast=str)
ENV_ID = config("ENV_ID", cast=str)

MARKET_REDIS_URL = config(
    "MARKET_REDIS_URL",
    default="redis://127.0.0.1:6379/1",
    cast=str,
)

MARKET_BROKER_URL = config(
    "MARKET_BROKER_URL",
    default=config(
        "CELERY_BROKER_URL",
        default="redis://127.0.0.1:6379/2",
        cast=str,
    ),
    cast=str,
)