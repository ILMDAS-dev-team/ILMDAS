"""Production-shaped settings. Deployment to the OSTA data center is a later story."""

from __future__ import annotations

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403

_debug_env = os.environ.get("DEBUG")
if _debug_env is not None and _debug_env.strip().lower() not in ("false", "0", "no", "off", ""):
    raise ImproperlyConfigured("DEBUG cannot be enabled in production.")

DEBUG = False
ENVIRONMENT = "production"

# Real email delivery in production: SMTP unless EMAIL_BACKEND names another provider.
# Base stays local-friendly (console backend, localhost:25, TLS off), so give the
# production SMTP path its usual submission defaults when the environment is silent.
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND") or "django.core.mail.backends.smtp.EmailBackend"
EMAIL_PORT = int(os.environ.get("EMAIL_PORT") or "587")
EMAIL_USE_TLS = (os.environ.get("EMAIL_USE_TLS") or "true").strip().lower() in (
    "true",
    "1",
    "yes",
)

# Account enumeration must never be exposed in production, whatever the environment
# variable says. The flag exists only for local password-reset testing.
PASSWORD_RESET_REVEAL_ACCOUNT_EXISTS = False

# Reset email leaves the request in a worker thread, so a known address does not take
# measurably longer than an unknown one.
NOTIFICATION_EMAIL_BACKGROUND = True

# SEC-05: HTTPS and cookie hardening
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = False  # enable only after review
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
# Staging/production serve the Next.js frontend from a different site than the API;
# browsers only attach the session cookie to cross-site credentialed requests when
# SameSite=None and Secure. Override to "Lax" only for a same-site deployment.
SESSION_COOKIE_SAMESITE = os.environ.get("SESSION_COOKIE_SAMESITE", "None")
CSRF_COOKIE_SAMESITE = os.environ.get("CSRF_COOKIE_SAMESITE", SESSION_COOKIE_SAMESITE)
SESSION_COOKIE_AGE = 60 * 60 * 8
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
