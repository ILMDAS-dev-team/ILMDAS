"""Settings shared by development, test, and production."""

from __future__ import annotations

import os
from pathlib import Path

import dj_database_url
from corsheaders.defaults import default_headers as default_cors_headers

from .env import load_env_file, require_env

load_env_file()
_required = require_env("SECRET_KEY", "DATABASE_URL")

BASE_DIR = Path(__file__).resolve().parents[2]

SECRET_KEY = _required["SECRET_KEY"]
DATABASES = {"default": dj_database_url.parse(_required["DATABASE_URL"], conn_max_age=60)}

DEBUG = False
ENVIRONMENT = os.environ.get("ILMDAS_ENVIRONMENT", "development")
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]

LANGUAGE_CODE = "en"
TIME_ZONE = "Africa/Addis_Ababa"
USE_I18N = True
USE_TZ = True

AUTH_USER_MODEL = "accounts.User"

# SRS FR-SEC-002: bcrypt/Argon2. Argon2 hashes new and changed passwords. The rest are
# Django's default hashers, kept so every existing hash stays recognised: User.save()
# re-hashes any value it cannot identify, which would destroy an unlisted hash.
# Django re-hashes older hashes as Argon2 on the next successful login.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {
            "min_length": 12,
        },
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

DATA_UPLOAD_MAX_MEMORY_SIZE = (
    20 * 1024 * 1024
)  # 20 MB ceiling to accommodate base64 payload overhead (SEC-09)
# Uploads larger than this are spooled to a temporary file instead of memory, so a
# video upload never sits in RAM (archive digital objects, ILMDAS-57).
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

ELASTICSEARCH_URL = os.environ.get("ELASTICSEARCH_URL", "")
ELASTICSEARCH_INDEX = os.environ.get("ELASTICSEARCH_INDEX", "ilmdas-catalogue")
ELASTICSEARCH_API_KEY = os.environ.get("ELASTICSEARCH_API_KEY", "")
ELASTICSEARCH_CA_CERTS = os.environ.get("ELASTICSEARCH_CA_CERTS", "")
ELASTICSEARCH_VERIFY_CERTS = os.environ.get(
    "ELASTICSEARCH_VERIFY_CERTS", "true"
).strip().lower() in ("true", "1", "yes")

S3_ENDPOINT_URL = os.environ.get("S3_ENDPOINT_URL", "")
S3_ACCESS_KEY_ID = os.environ.get("S3_ACCESS_KEY_ID", "")
S3_SECRET_ACCESS_KEY = os.environ.get("S3_SECRET_ACCESS_KEY", "")
S3_BUCKET_NAME = os.environ.get("S3_BUCKET_NAME", "")
S3_REGION = os.environ.get("S3_REGION", "us-east-1")
# Antivirus scanning (SEC-09). Uploads are sent to a ClamAV clamd daemon via its
# INSTREAM protocol. Leave both host and socket blank to stay fail-closed pending.
AV_SCANNER_HOST = os.environ.get("AV_SCANNER_HOST", "").strip()
AV_SCANNER_PORT = int(os.environ.get("AV_SCANNER_PORT") or "3310")
AV_SCANNER_SOCKET = os.environ.get("AV_SCANNER_SOCKET", "").strip()
AV_SCANNER_TIMEOUT = float(os.environ.get("AV_SCANNER_TIMEOUT") or "60")
IIIF_ENDPOINT = os.environ.get("IIIF_ENDPOINT", "")
IIIF_FIXTURE_IDENTIFIER = os.environ.get("IIIF_FIXTURE_IDENTIFIER", "fixture-image")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "anymail",
    "apps.accounts",
    "apps.audit",
    "apps.core",
    "apps.homepage",
    "apps.catalogue",
    "apps.circulation",
    "apps.archive",
    "apps.notifications",
    "apps.publishing",
    "apps.payments",
    "apps.membership",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.CorrelationIdMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    }
]

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "100/day",
        "user": "1000/day",
        "login": "5/minute",
        "upload": "20/minute",
        "registration": "10/hour",
        "password_reset": "3/minute",  # pragma: allowlist secret
        # Password-policy failures count toward the limit, so leave room for a
        # legitimate link holder to correct a weak choice without being blocked.
        "password_reset_confirm": "10/minute",  # pragma: allowlist secret
        "password_change": "5/minute",  # pragma: allowlist secret
        # Public catalogue browsing (apps.catalogue.throttling): several requests a page.
        "catalogue_browse": "120/minute",
        "catalogue_browse_user": "240/minute",
        # Playing audio or video asks for the file in parts (one request per seek).
        "catalogue_media": "600/minute",
        "catalogue_media_user": "1200/minute",
        # Public read-only pages (homepage content, membership plans): every public page
        # loads the homepage payload plus its own data, so the daily anonymous limit
        # would block ordinary browsing. Per minute, like the catalogue.
        "public_content": "120/minute",
        "public_content_user": "240/minute",
    },
}

# Largest file an archivist may upload as a digital object (ILMDAS-57), in bytes, per
# kind. Files are streamed to object storage and back, never held in memory. In
# production the reverse proxy's request body limit must allow the largest of these.
_MB = 1024 * 1024
ARCHIVE_MAX_BYTES_DOCUMENT = int(os.environ.get("ARCHIVE_MAX_BYTES_DOCUMENT") or 100 * _MB)
ARCHIVE_MAX_BYTES_IMAGE = int(os.environ.get("ARCHIVE_MAX_BYTES_IMAGE") or 200 * _MB)
ARCHIVE_MAX_BYTES_AUDIO = int(os.environ.get("ARCHIVE_MAX_BYTES_AUDIO") or 300 * _MB)
ARCHIVE_MAX_BYTES_VIDEO = int(os.environ.get("ARCHIVE_MAX_BYTES_VIDEO") or 1024 * _MB)

# Registration and invite emails (ILMDAS-549). The provider is an open decision
# (ILMDAS-119): Django's email backend is the adapter, so a provider only needs settings.
# Development prints emails to the console; production selects SMTP in its own module.
# Blank values (as in .env.example) fall back to the defaults.
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND") or "django.core.mail.backends.console.EmailBackend"
EMAIL_HOST = os.environ.get("EMAIL_HOST") or "localhost"
EMAIL_PORT = int(os.environ.get("EMAIL_PORT") or "25")
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = (os.environ.get("EMAIL_USE_TLS") or "false").strip().lower() in (
    "true",
    "1",
    "yes",
)
EMAIL_USE_SSL = (os.environ.get("EMAIL_USE_SSL") or "false").strip().lower() in (
    "true",
    "1",
    "yes",
)
EMAIL_TIMEOUT = int(os.environ.get("EMAIL_TIMEOUT") or "10")
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL") or "ILMDAS <no-reply@localhost>"
# Links in emails point at the Next.js frontend.
FRONTEND_BASE_URL = (os.environ.get("FRONTEND_BASE_URL") or "http://localhost:3010").rstrip("/")
# Invite and email-verification links expire after this many seconds (3 days).
PASSWORD_RESET_TIMEOUT = int(os.environ.get("ACCOUNT_LINK_TIMEOUT_SECONDS") or str(3 * 24 * 3600))

# Password reset (ILMDAS-30). The custom reset token has its own TTL; Django's
# PASSWORD_RESET_TIMEOUT above covers the invite and verification links.
PASSWORD_RESET_TOKEN_TTL_SECONDS = int(os.environ.get("PASSWORD_RESET_TOKEN_TTL_SECONDS") or "1800")
# Off everywhere. Only the development settings module reads the environment variable.
PASSWORD_RESET_REVEAL_ACCOUNT_EXISTS = False
# Production dispatches token issuance and reset email in a background thread so
# response time does not reveal whether the account exists. Local development and
# tests stay synchronous.
NOTIFICATION_EMAIL_BACKGROUND = False
NOTIFICATION_EMAIL_PROVIDER = (
    os.environ.get("NOTIFICATION_EMAIL_PROVIDER")
    or "apps.notifications.providers.EmailBackendProvider"
)

# django-anymail reads its provider credentials from ANYMAIL. Only the Brevo backend is
# enabled here. The sender must be a verified Brevo sender or domain.
BREVO_API_KEY = os.environ.get("BREVO_API_KEY", "")
ANYMAIL = {
    "BREVO_API_KEY": BREVO_API_KEY,
}


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in ("true", "1", "yes", "on")


CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        "CORS_ALLOWED_ORIGINS", "http://localhost:3010,http://127.0.0.1:3010"
    ).split(",")
    if origin.strip()
]
# The frontend (another origin in development) sends the session cookie and the
# CSRF token, so credentialed CORS requests must be allowed for these origins.
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = (*default_cors_headers, "x-correlation-id")
CORS_EXPOSE_HEADERS = ["Content-Disposition", "X-Correlation-ID"]
# Django checks the Origin header of unsafe requests against this list.
CSRF_TRUSTED_ORIGINS = list(CORS_ALLOWED_ORIGINS)

# Payments (ILMDAS-64). Online payment stays off until a provider is chosen and a
# channel is approved: "disabled" answers every attempt with a controlled 503. "chapa"
# is the approved gateway; "fake" is for tests and refuses to run in production.
# Secrets are read here from the environment only, never stored in the database.
PAYMENTS_PROVIDER = (os.environ.get("PAYMENTS_PROVIDER") or "disabled").strip().lower()
# One local slot (Telebirr, CBE Birr, banks) and one international slot (VISA /
# Mastercard). A slot takes payments only once it is approved.
PAYMENTS_LOCAL_CHANNEL_APPROVED = (
    os.environ.get("PAYMENTS_LOCAL_CHANNEL_APPROVED") or "false"
).strip().lower() in ("true", "1", "yes")
PAYMENTS_INTERNATIONAL_CHANNEL_APPROVED = (
    os.environ.get("PAYMENTS_INTERNATIONAL_CHANNEL_APPROVED") or "false"
).strip().lower() in ("true", "1", "yes")
# Services members may pay for online (ILMDAS-63), comma-separated. Empty until the
# fees are approved: e.g. "membership_request". The amount always comes from the
# service itself (a membership request's price), never from the browser.
PAYMENTS_ENABLED_SERVICES = frozenset(
    name.strip()
    for name in (os.environ.get("PAYMENTS_ENABLED_SERVICES") or "").split(",")
    if name.strip()
)
# Where Chapa sends the payer back to, and where it reports the result.
# How long a member's pending checkout link is handed back before a fresh payment is
# started; older ones are checked with the provider and closed (ILMDAS-63).
PAYMENTS_CHECKOUT_RESUME_MINUTES = int(os.environ.get("PAYMENTS_CHECKOUT_RESUME_MINUTES") or "30")
PAYMENTS_RETURN_URL = os.environ.get("PAYMENTS_RETURN_URL", "")
PAYMENTS_CALLBACK_URL = os.environ.get("PAYMENTS_CALLBACK_URL", "")
CHAPA_BASE_URL = os.environ.get("CHAPA_BASE_URL") or "https://api.chapa.co/v1"
CHAPA_SECRET_KEY = os.environ.get("CHAPA_SECRET_KEY", "")
CHAPA_WEBHOOK_SECRET = os.environ.get("CHAPA_WEBHOOK_SECRET", "")
CHAPA_TIMEOUT_SECONDS = int(os.environ.get("CHAPA_TIMEOUT_SECONDS") or "15")

# Logging (ILMDAS-67). Every handler runs the redacting filter first, so card numbers,
# bearer tokens, provider keys and secret-looking values are masked whatever logger
# wrote them. Django's own loggers are routed through the same handlers instead of
# its defaults, which would write without the filter.
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "redact": {"()": "apps.core.redaction.RedactingFilter"},
    },
    "formatters": {
        "standard": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
        "django.server": {
            "()": "django.utils.log.ServerFormatter",
            "format": "[{server_time}] {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["redact"],
            "formatter": "standard",
        },
        "django.server": {
            "class": "logging.StreamHandler",
            "filters": ["redact"],
            "formatter": "django.server",
        },
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
        "django.server": {
            "handlers": ["django.server"],
            "level": "INFO",
            "propagate": False,
        },
    },
}

# Cross-origin session cookies (staging frontend and API on different hosts).
# Browsers only send a cookie across sites when it is SameSite=None and Secure.
# Local development keeps Lax over HTTP; staging/production can set
# SESSION_COOKIE_SAMESITE=None (production forces Secure=True).
SESSION_COOKIE_SAMESITE = os.environ.get("SESSION_COOKIE_SAMESITE", "Lax")
CSRF_COOKIE_SAMESITE = os.environ.get("CSRF_COOKIE_SAMESITE", SESSION_COOKIE_SAMESITE)
SESSION_COOKIE_SECURE = _env_bool("SESSION_COOKIE_SECURE")
CSRF_COOKIE_SECURE = _env_bool("CSRF_COOKIE_SECURE", SESSION_COOKIE_SECURE)
SESSION_COOKIE_DOMAIN = os.environ.get("SESSION_COOKIE_DOMAIN") or None
CSRF_COOKIE_DOMAIN = os.environ.get("CSRF_COOKIE_DOMAIN") or SESSION_COOKIE_DOMAIN
SESSION_COOKIE_HTTPONLY = True
