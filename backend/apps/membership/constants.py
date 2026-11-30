"""Roles and limits for membership (ILMDAS-553, ILMDAS-554)."""

from __future__ import annotations

from apps.accounts.constants import ROLE_LIBRARIAN, ROLE_MANAGER, ROLE_SYSTEM_ADMINISTRATOR

# Who may create, edit and retire membership plans.
PLAN_MANAGER_ROLES = (ROLE_SYSTEM_ADMINISTRATOR, ROLE_MANAGER)

# Who may record payments and approve or reject membership requests.
MEMBERSHIP_APPROVER_ROLES = (ROLE_SYSTEM_ADMINISTRATOR, ROLE_MANAGER, ROLE_LIBRARIAN)

# Who may register and maintain member records (ILMDAS-32). Librarians keep the
# register day to day; managers and administrators oversee it.
MEMBER_MANAGER_ROLES = (ROLE_SYSTEM_ADMINISTRATOR, ROLE_MANAGER, ROLE_LIBRARIAN)

# Prefix for the human-readable, server-generated member number (ILMDAS-32).
MEMBER_NUMBER_PREFIX = "MBR"

# Shown when registration or an update matches an existing member. The caller must
# confirm before the record is written (the duplicate rule blocks by default).
DUPLICATE_MEMBER_MESSAGE = (
    "A member with matching details may already exist. "
    "Confirm that this is a different person to register them."
)

# Identity-matching fields for duplicate detection (ILMDAS-32). A candidate matches
# when the full name matches and at least one of the contact fields matches. The
# rule is deliberately conservative so staff are warned, not blocked, and no
# existing member's details are revealed.
DUPLICATE_MATCH_FIELDS = ("first_name", "last_name", "email", "phone")

# Identity and supporting documents uploaded with a membership request.
ALLOWED_DOCUMENT_TYPES = frozenset({"application/pdf", "image/jpeg", "image/png"})
MAX_DOCUMENT_BYTES = 5 * 1024 * 1024
MAX_DOCUMENTS_PER_REQUEST = 5
