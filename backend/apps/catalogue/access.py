"""Who may read a catalogue resource (ILMDAS-547).

- Public books are free: anyone may read them, signed in or not, with or without a
  membership. A member whose plan has ended keeps reading them.
- Members-only books are open to an active member whose current plan covers the
  book's subject (``MembershipPlan.covered_subjects``). When the plan ends, or the
  member is suspended, they are closed again.
- Restricted items open to an active member whose plan has restricted archive access
  (``MembershipPlan.restricted_archive_access``), and to catalogue staff.
- Staff-only items are for catalogue staff.
- Drafts are only visible to catalogue staff.

The search and reader screens (ILMDAS-41, ILMDAS-55) use ``can_read`` and the access
endpoint rather than checking access levels themselves.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.db.models import Q

from apps.membership import services as membership
from apps.membership.models import MembershipPlan

from .constants import CATALOGUE_MANAGER_ROLES
from .models import Resource

# Reasons returned with a decision, so the client can explain it.
PUBLIC = "public"
PLAN = "plan"
STAFF = "staff"
SIGN_IN = "sign_in"
NO_MEMBERSHIP = "no_membership"
NOT_IN_PLAN = "not_in_plan"
STAFF_ONLY = "staff_only"
NOT_FOUND = "not_found"


@dataclass(frozen=True)
class AccessDecision:
    allowed: bool
    reason: str


def is_catalogue_staff(user: Any) -> bool:
    return bool(
        getattr(user, "is_authenticated", False)
        and (user.is_superuser or user.has_any_role(*CATALOGUE_MANAGER_ROLES))
    )


def can_read(user: Any, resource: Resource) -> AccessDecision:
    """Whether ``user`` (possibly anonymous) may read ``resource``, and why."""
    staff = is_catalogue_staff(user)
    if resource.status != Resource.ResourceStatus.PUBLISHED and not staff:
        return AccessDecision(False, NOT_FOUND)

    level = resource.access_level
    if level == Resource.AccessLevel.PUBLIC:
        return AccessDecision(True, PUBLIC)
    if staff:
        return AccessDecision(True, STAFF)
    if level not in (Resource.AccessLevel.MEMBER, Resource.AccessLevel.RESTRICTED):
        return AccessDecision(False, STAFF_ONLY)
    if not getattr(user, "is_authenticated", False):
        return AccessDecision(False, SIGN_IN)
    plan = membership.active_plan(user)
    if plan is None:
        return AccessDecision(False, NO_MEMBERSHIP)
    if level == Resource.AccessLevel.RESTRICTED:
        return AccessDecision(
            plan.restricted_archive_access, PLAN if plan.restricted_archive_access else NOT_IN_PLAN
        )
    if resource.category in (plan.covered_subjects or []):
        return AccessDecision(True, PLAN)
    return AccessDecision(False, NOT_IN_PLAN)


def unlocking_plans(resource: Resource) -> list[MembershipPlan]:
    """Plans on offer that open this members-only or restricted item, free plans first."""
    plans = MembershipPlan.objects.filter(
        Q(is_active=True) & Q(category__is_active=True)
    ).select_related("category")
    if resource.access_level == Resource.AccessLevel.RESTRICTED:
        matching = [p for p in plans if p.restricted_archive_access]
    elif resource.access_level == Resource.AccessLevel.MEMBER and resource.category:
        # covered_subjects is a JSON list; filter in Python so it works on every database.
        matching = [p for p in plans if resource.category in (p.covered_subjects or [])]
    else:
        return []
    return sorted(matching, key=lambda p: (not p.is_free, p.price, p.sort_order, p.name))
