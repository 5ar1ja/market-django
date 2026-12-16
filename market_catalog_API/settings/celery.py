import os

from celery import Celery
<<<<<<< HEAD

from settings.conf import ENV_ID


os.environ.setdefault("DJANGO_SETTINGS_MODULE", f"settings.env.{ENV_ID}")

app = Celery("market_catalog_API")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
=======
from decouple import config

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    f"settings.env.{config('ENV_ID')}",
)

app = Celery("market")
app.config_from_object(
    "django.conf:settings",
    namespace="CELERY",
)
app.autodiscover_tasks()
>>>>>>> 2b3632fe52d1b247a0445210188237235550c42f
