"""Local development settings. Required variables still come from the environment."""

import os

from .base import *  # noqa: F403

DEBUG = True
ENVIRONMENT = "development"

# Debug-only aid for the reset form. This module is the only one that reads the
# variable, so production and test cannot enable account disclosure.
PASSWORD_RESET_REVEAL_ACCOUNT_EXISTS = os.environ.get(
    "PASSWORD_RESET_REVEAL_ACCOUNT_EXISTS", "false"
).strip().lower() in ("true", "1", "yes")
