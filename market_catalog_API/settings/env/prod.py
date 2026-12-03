# python imports
from decouple import config  # noqa: I001

# local imports
from settings.base import *


DEBUG = False

ALLOWED_HOSTS = [""]


DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": "db.sqlite3",
    }
}

MAILERS = {
    "default": {
        "BACKEND": config(
            "MAILER_BACKEND", default="django.core.mail.backends.smtp.EmailBackend"
        ),
        "OPTIONS": {
            "host": config("MAILER_HOST", default="localhost"),
            "port": config("MAILER_PORT", cast=int, default=25),
            "username": config("MAILER_USERNAME", default=""),
            "password": config("MAILER_PASSWORD", default=""),
            "use_tls": config("MAILER_USE_TLS", cast=bool, default=False),
        },
    }
}
