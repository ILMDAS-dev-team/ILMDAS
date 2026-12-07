"""Roles and limits for catalogue resource records (ILMDAS-37)."""

from __future__ import annotations

from apps.accounts.constants import (
    ROLE_DIGITAL_ARCHIVIST,
    ROLE_LIBRARIAN,
    ROLE_SYSTEM_ADMINISTRATOR,
)

# Who may create, view and edit e-book records. Library and archive staff keep the
# catalogue; administrators oversee it.
CATALOGUE_MANAGER_ROLES = (
    ROLE_SYSTEM_ADMINISTRATOR,
    ROLE_LIBRARIAN,
    ROLE_DIGITAL_ARCHIVIST,
)

# Prefix for the opaque, server-generated resource identifier. The identifier is
# assigned once and is never reused, even if a record is removed later.
RESOURCE_IDENTIFIER_PREFIX = "RES"
