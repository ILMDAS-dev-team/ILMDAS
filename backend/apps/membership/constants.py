"""Roles and limits for membership (ILMDAS-553, ILMDAS-554)."""

from __future__ import annotations

from apps.accounts.constants import ROLE_LIBRARIAN, ROLE_MANAGER, ROLE_SYSTEM_ADMINISTRATOR

# Who may create, edit and retire membership plans.
PLAN_MANAGER_ROLES = (ROLE_SYSTEM_ADMINISTRATOR, ROLE_MANAGER)

# Who may add, edit and retire member categories and statuses (ILMDAS-33).
REFERENCE_DATA_ROLES = (ROLE_SYSTEM_ADMINISTRATOR,)

# Who may record payments and approve or reject membership requests.
MEMBERSHIP_APPROVER_ROLES = (ROLE_SYSTEM_ADMINISTRATOR, ROLE_MANAGER, ROLE_LIBRARIAN)

# Who may view and maintain member records (ILMDAS-32). Records are created by
# approving a paid membership request; librarians keep them day to day.
MEMBER_MANAGER_ROLES = (ROLE_SYSTEM_ADMINISTRATOR, ROLE_MANAGER, ROLE_LIBRARIAN)

# A current member may renew in the last days of their period; the new period starts
# when the current one ends (ILMDAS-547).
RENEWAL_WINDOW_DAYS = 30

# Prefix for the human-readable, server-generated member number (ILMDAS-32).
MEMBER_NUMBER_PREFIX = "MBR"

# Identity and supporting documents uploaded with a membership request.
ALLOWED_DOCUMENT_TYPES = frozenset({"application/pdf", "image/jpeg", "image/png"})
MAX_DOCUMENT_BYTES = 5 * 1024 * 1024
MAX_DOCUMENTS_PER_REQUEST = 5
