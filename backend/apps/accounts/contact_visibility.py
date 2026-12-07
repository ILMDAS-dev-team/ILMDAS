"""Centralized contact-data visibility rules (ILMDAS-36 / FR-MEM-006 / FR-SEC-001).

Member profile and contact fields are shown in full only to the member viewing
their own record and to authorized staff (librarians and administrators). Every
other authenticated caller sees masked values, and unauthenticated callers get
the fields omitted from the response entirely.

The rules live here, in one place, so serializers and views share a single
implementation. Callers are resolved from the authenticated account (never from
a client-supplied role, member id, or ownership flag), and ownership is decided
by comparing the caller's primary key with the target record's, so changing the
member id in a URL cannot grant access to another member's full details.
"""

from __future__ import annotations

from contextlib import suppress
from enum import Enum
from typing import Any

from apps.accounts.constants import ROLE_LIBRARIAN, ROLE_SYSTEM_ADMINISTRATOR

# The profile/contact fields these rules govern. Serializers list the subset they
# expose; the functions here only touch fields that are actually present.
CONTACT_FIELDS: tuple[str, ...] = (
    "email",
    "phone",
    "mobile",
    "telephone",
    "address",
    "first_name",
    "last_name",
    "full_name",
    "name",
)


class ContactVisibility(str, Enum):
    """How much contact data a caller may see for a given record."""

    FULL = "full"
    MASKED = "masked"
    NONE = "none"


def _is_authenticated(user: Any) -> bool:
    return bool(user is not None and getattr(user, "is_authenticated", False))


def is_authorized_staff(user: Any) -> bool:
    """True for the roles allowed to see full contact data (librarian, administrator).

    Superusers are treated as administrators, matching the ``HasRole`` permission.
    """

    if not _is_authenticated(user):
        return False
    if getattr(user, "is_superuser", False):
        return True
    has_any_role = getattr(user, "has_any_role", None)
    if has_any_role is None:
        return False
    return bool(has_any_role(ROLE_SYSTEM_ADMINISTRATOR, ROLE_LIBRARIAN))


def resolve_contact_visibility(caller: Any, target: Any = None) -> ContactVisibility:
    """Decide the visibility for ``caller`` viewing ``target``.

    ``target`` is the member record being serialized. Ownership (full access) is
    granted when the caller is the target itself; staff always get full access.
    """

    if not _is_authenticated(caller):
        return ContactVisibility.NONE
    if is_authorized_staff(caller):
        return ContactVisibility.FULL
    caller_pk = getattr(caller, "pk", None)
    target_pk = getattr(target, "pk", None)
    if caller_pk is not None and caller_pk == target_pk:
        return ContactVisibility.FULL
    return ContactVisibility.MASKED


def request_contact_visibility(request: Any, target: Any = None) -> ContactVisibility:
    """Resolver for a DRF request, caching the (per-request) staff check.

    The staff check hits the ``UserRole`` table; caching it on the request keeps a
    list endpoint from re-running it for every serialized row.
    """

    if request is None:
        return ContactVisibility.NONE
    caller = getattr(request, "user", None)
    if not _is_authenticated(caller):
        return ContactVisibility.NONE
    cached = getattr(request, "_contact_staff", None)
    if cached is None:
        cached = is_authorized_staff(caller)
        # Per-request memo; some request-like objects reject attribute assignment.
        with suppress(AttributeError, TypeError):
            request._contact_staff = cached
    if cached:
        return ContactVisibility.FULL
    target_pk = getattr(target, "pk", None)
    caller_pk = getattr(caller, "pk", None)
    if caller_pk is not None and caller_pk == target_pk:
        return ContactVisibility.FULL
    return ContactVisibility.MASKED


# ---- Masking ----


def _mask_keeping_edges(value: str, head: int, tail: int) -> str:
    """Replace the middle of ``value`` with ``*`` while keeping ``head``/``tail`` chars."""

    if len(value) <= head + tail:
        return "*" * len(value)
    middle = len(value) - head - tail
    end = value[-tail:] if tail else ""
    return f"{value[:head]}{'*' * middle}{end}"


def mask_email(value: Any) -> Any:
    """``ifnan@example.com`` -> ``if***@example.com``.

    Null, empty, and values without a usable ``@`` are masked generically (or left
    as-is when there is nothing to mask), so a missing value never looks present.
    """

    if not isinstance(value, str) or not value.strip():
        return value
    text = value.strip()
    local, sep, domain = text.partition("@")
    if not sep or not local or not domain:
        return _mask_keeping_edges(text, 2, 0)
    return f"{_mask_keeping_edges(local, 2, 0)}@{domain}"


def mask_phone(value: Any) -> Any:
    """``+251912345`` -> ``********45`` (keeps only the last two digits).

    Earlier rules kept a country prefix and most of the number, which left the value
    effectively guessable. Since this is the only protection for non-staff callers,
    hide everything except the last two digits.
    """

    if not isinstance(value, str) or not value.strip():
        return value
    text = value.strip()
    return _mask_keeping_edges(text, 0, 2)


def mask_address(value: Any) -> Any:
    """Obscure everything but the first two characters of the first line."""

    if not isinstance(value, str) or not value.strip():
        return value
    first_line = value.strip().splitlines()[0]
    return _mask_keeping_edges(first_line, 2, 0)


def mask_name(value: Any) -> Any:
    """``Chaltu`` -> ``C*****`` (keeps the first initial only)."""

    if not isinstance(value, str) or not value.strip():
        return value
    text = value.strip()
    return _mask_keeping_edges(text, 1, 0)


_MASKERS = {
    "email": mask_email,
    "phone": mask_phone,
    "mobile": mask_phone,
    "telephone": mask_phone,
    "address": mask_address,
    "first_name": mask_name,
    "last_name": mask_name,
    "full_name": mask_name,
    "name": mask_name,
}


def mask_contact_field(field: str, value: Any) -> Any:
    """Mask one contact field according to its name (generic mask as a fallback)."""

    masker = _MASKERS.get(field)
    if masker is None:
        if not isinstance(value, str) or not value.strip():
            return value
        return _mask_keeping_edges(value.strip(), 2, 0)
    return masker(value)


def apply_contact_visibility(
    data: dict[str, Any], visibility: ContactVisibility, fields: tuple[str, ...] = CONTACT_FIELDS
) -> dict[str, Any]:
    """Return ``data`` with contact ``fields`` masked or removed per ``visibility``.

    ``FULL`` leaves the data untouched, ``MASKED`` replaces present values with a
    masked form, and ``NONE`` removes the keys so public responses never serialize
    the values at all (masking is never a substitute for omission in public output).
    """

    if visibility == ContactVisibility.FULL:
        return data
    for field in fields:
        if field not in data:
            continue
        if visibility == ContactVisibility.NONE:
            data.pop(field, None)
        else:
            data[field] = mask_contact_field(field, data[field])
    return data


__all__ = [
    "CONTACT_FIELDS",
    "ContactVisibility",
    "apply_contact_visibility",
    "is_authorized_staff",
    "mask_address",
    "mask_contact_field",
    "mask_email",
    "mask_name",
    "mask_phone",
    "request_contact_visibility",
    "resolve_contact_visibility",
]
