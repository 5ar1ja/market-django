from decouple import config

SECRET_KEY = config("SECRET_KEY", cast=str)
ENV_ID = config("ENV_ID", cast=str)


REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.BasicAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
}
