"""Roles and limits for payments (ILMDAS-66)."""

from __future__ import annotations

from apps.accounts.constants import ROLE_LIBRARIAN, ROLE_MANAGER, ROLE_SYSTEM_ADMINISTRATOR

# Who may see the payment reconciliation list. The same staff record membership
# payments today (``MEMBERSHIP_APPROVER_ROLES``).
PAYMENT_STAFF_ROLES = (ROLE_SYSTEM_ADMINISTRATOR, ROLE_MANAGER, ROLE_LIBRARIAN)

# Prefix for the server-generated local reference, also sent to the provider as tx_ref.
LOCAL_REFERENCE_PREFIX = "PAY"
