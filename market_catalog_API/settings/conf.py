from celery.schedules import crontab
from decouple import config

SECRET_KEY = config("SECRET_KEY", cast=str)
ENV_ID = config("ENV_ID", cast=str)


REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.BasicAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
}


CELERY_BROKER_URL = config(
    "CELERY_BROKER_URL", default="redis://localhost:6379/0", cast=str
)
CELERY_BEAT_SCHEDULE = {
    "find-overdue-reviews": {
        "task": "apps.reviews.tasks.find_overdue_reviews",
        "schedule": crontab(hour=9, minute=0),
    },
}
