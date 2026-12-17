"""Gunicorn settings for the production image (ILMDAS-67).

Gunicorn writes its error and access logs through its own handlers, not Django's
``LOGGING``. ``logconfig_dict`` replaces those handlers with ones that run the same
redacting filter, so a card number or token in a request URL is masked in the access
log too. Both logs go to stdout/stderr for the container runtime to collect.

    gunicorn config.wsgi:application --config config/gunicorn.conf.py
"""

from __future__ import annotations

import os

bind = os.environ.get("GUNICORN_BIND", "0.0.0.0:8010")
workers = int(os.environ.get("GUNICORN_WORKERS", "4"))
timeout = 120

logconfig_dict = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"redact": {"()": "apps.core.redaction.RedactingFilter"}},
    "formatters": {
        "generic": {
            "format": "%(asctime)s [%(process)d] [%(levelname)s] %(message)s",
            "datefmt": "[%Y-%m-%d %H:%M:%S %z]",
        },
    },
    "handlers": {
        "error_console": {
            "class": "logging.StreamHandler",
            "formatter": "generic",
            "filters": ["redact"],
            "stream": "ext://sys.stderr",
        },
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "generic",
            "filters": ["redact"],
            "stream": "ext://sys.stdout",
        },
    },
    "loggers": {
        "gunicorn.error": {"level": "INFO", "handlers": ["error_console"], "propagate": False},
        "gunicorn.access": {"level": "INFO", "handlers": ["console"], "propagate": False},
    },
}
