"""Test settings. Values here are fixtures, not credentials."""

import os

os.environ["ILMDAS_SKIP_ENV_FILE"] = "1"
os.environ.setdefault("SECRET_KEY", "test-only-secret")
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "sqlite:///test.sqlite3")
os.environ["ILMDAS_ENVIRONMENT"] = "test"
os.environ["S3_ENDPOINT_URL"] = os.environ.get("TEST_S3_ENDPOINT_URL", "")
os.environ["S3_BUCKET_NAME"] = os.environ.get("TEST_S3_BUCKET_NAME", "")
os.environ["ELASTICSEARCH_URL"] = os.environ.get("TEST_ELASTICSEARCH_URL", "")
os.environ["IIIF_ENDPOINT"] = os.environ.get("TEST_IIIF_ENDPOINT", "")

from .base import *  # noqa: E402,F403

DEBUG = False
ENVIRONMENT = "test"
DATABASES = {
    "default": dj_database_url.parse(
        os.environ.get("TEST_DATABASE_URL", "sqlite:///test.sqlite3"),
        conn_max_age=0,
    )
}
S3_ENDPOINT_URL = os.environ.get("TEST_S3_ENDPOINT_URL", "")
S3_BUCKET_NAME = os.environ.get("TEST_S3_BUCKET_NAME", "")
ELASTICSEARCH_URL = os.environ.get("TEST_ELASTICSEARCH_URL", "")
# Tests exercise the ClamAV protocol with local fake clamd servers by overriding
# these settings. Never inherit a live compose scanner during the test suite.
AV_SCANNER_HOST = ""
AV_SCANNER_PORT = 3310
AV_SCANNER_SOCKET = ""
AV_SCANNER_TIMEOUT = 2.0
# Do not inherit live dev email/debug settings from the container environment.
NOTIFICATION_EMAIL_PROVIDER = ""
NOTIFICATION_EMAIL_BACKGROUND = False
EMAIL_HOST = ""
EMAIL_HOST_USER = ""
EMAIL_HOST_PASSWORD = ""
BREVO_API_KEY = ""
ANYMAIL = {"BREVO_API_KEY": ""}
DEFAULT_FROM_EMAIL = ""
PASSWORD_RESET_REVEAL_ACCOUNT_EXISTS = False
REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_THROTTLE_RATES": {
        "anon": "1000/minute",
        "user": "1000/minute",
        "login": "1000/minute",
        "upload": "1000/minute",
        "registration": "1000/minute",
        "password_reset": "1000/minute",  # pragma: allowlist secret
        "password_reset_confirm": "1000/minute",  # pragma: allowlist secret
        "password_change": "1000/minute",  # pragma: allowlist secret
        "catalogue_browse": "1000/minute",
        "catalogue_browse_user": "1000/minute",
        "catalogue_media": "1000/minute",
        "catalogue_media_user": "1000/minute",
        "public_content": "1000/minute",
        "public_content_user": "1000/minute",
    },
}
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
