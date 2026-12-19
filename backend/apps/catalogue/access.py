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

from django.db.models import F, Q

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


@dataclass(frozen=True)
class ReaderContext:
    """What access decisions need to know about a reader, worked out once per request.

    A list of items asks about many resources for the same reader; this keeps it to
    one membership lookup instead of one per item.
    """

    authenticated: bool
    staff: bool
    plan: MembershipPlan | None


def reader_context(user: Any) -> ReaderContext:
    authenticated = bool(getattr(user, "is_authenticated", False))
    staff = is_catalogue_staff(user)
    plan = membership.active_plan(user) if authenticated and not staff else None
    return ReaderContext(authenticated=authenticated, staff=staff, plan=plan)


def decide(reader: ReaderContext, resource: Resource, level: str | None = None) -> AccessDecision:
    """Whether the reader may read ``resource``, and why.

    ``level`` is a digital object's own access level. It can only tighten access: the
    reader must pass both the record's level and the object's, so a public file on a
    restricted record stays restricted.
    """
    if resource.status != Resource.ResourceStatus.PUBLISHED and not reader.staff:
        return AccessDecision(False, NOT_FOUND)

    # Acquisition model and access scope refine who may read an e-book. Legacy
    # records with neither field set keep the access-level rules unchanged.
    acquired = _decide_acquisition(reader, resource)
    if acquired is not None:
        if not acquired.allowed:
            return acquired
        record = acquired
    else:
        record = _decide_level(reader, resource, resource.access_level)
    if not level or level == resource.access_level or not record.allowed:
        return record
    return _decide_level(reader, resource, level)


def _decide_acquisition(reader: ReaderContext, resource: Resource) -> AccessDecision | None:
    """Open access is free to read; a subscription needs an active plan.

    Other acquisition models (purchased, DDA) follow the access level and scope.
    Staff-only and on-campus scopes remain at their level restrictions.
    """
    model = resource.acquisition_model
    scope = resource.access_scope
    if not model:
        return None
    if (
        scope == Resource.AccessScope.STAFF_ONLY
        or resource.access_level == Resource.AccessLevel.STAFF
    ):
        return _decide_level(reader, resource, Resource.AccessLevel.STAFF)
    if scope == Resource.AccessScope.ON_CAMPUS_ONLY:
        return _decide_level(reader, resource, Resource.AccessLevel.RESTRICTED)
    if model == Resource.AcquisitionModel.OPEN_ACCESS:
        if scope == Resource.AccessScope.REGISTERED_MEMBERS and not (
            reader.authenticated or reader.staff
        ):
            return AccessDecision(False, SIGN_IN)
        return AccessDecision(True, PUBLIC)
    if model == Resource.AcquisitionModel.SUBSCRIPTION:
        if reader.staff:
            return AccessDecision(True, STAFF)
        if not reader.authenticated:
            return AccessDecision(False, SIGN_IN)
        if reader.plan is None:
            return AccessDecision(False, NO_MEMBERSHIP)
        return AccessDecision(True, PLAN)
    return None


def _decide_level(reader: ReaderContext, resource: Resource, level: str) -> AccessDecision:
    if level == Resource.AccessLevel.PUBLIC:
        return AccessDecision(True, PUBLIC)
    if reader.staff:
        return AccessDecision(True, STAFF)
    if level not in (Resource.AccessLevel.MEMBER, Resource.AccessLevel.RESTRICTED):
        return AccessDecision(False, STAFF_ONLY)
    if not reader.authenticated:
        return AccessDecision(False, SIGN_IN)
    plan = reader.plan
    if plan is None:
        return AccessDecision(False, NO_MEMBERSHIP)
    if level == Resource.AccessLevel.RESTRICTED:
        return AccessDecision(
            plan.restricted_archive_access, PLAN if plan.restricted_archive_access else NOT_IN_PLAN
        )
    subjects = set(plan.covered_subjects or [])
    if subjects and subjects.intersection(resource.subject_codes):
        return AccessDecision(True, PLAN)
    return AccessDecision(False, NOT_IN_PLAN)


def _decide_level_q(reader: ReaderContext, level_field: str) -> Q:
    """The database form of ``_decide_level`` for a non-staff reader."""
    allowed = Q(**{level_field: Resource.AccessLevel.PUBLIC})
    plan = reader.plan
    if plan is not None:
        if plan.restricted_archive_access:
            allowed |= Q(**{level_field: Resource.AccessLevel.RESTRICTED})
        subjects = plan.covered_subjects or []
        if subjects:
            category_match = Q(resource__category__in=subjects) | Q(
                resource__categories__code__in=subjects
            )
            allowed |= Q(**{level_field: Resource.AccessLevel.MEMBER}) & category_match
    return allowed


def _record_level_q(reader: ReaderContext) -> Q:
    """The database form of ``decide(reader, resource)`` for a non-staff reader.

    Mirrors ``_decide_acquisition`` and ``_decide_level`` exactly:
    - staff-only scopes and levels never open to other readers;
    - on-campus-only scopes need a plan with restricted archive access;
    - open access is free, except registered-members scope which needs a sign-in;
    - subscription needs an active membership plan regardless of its subjects;
    - purchased, DDA and legacy records follow the access-level rules.
    """
    impossible = Q(pk__isnull=True)
    model_set = ~Q(resource__acquisition_model="")
    staff_block = Q(resource__access_level=Resource.AccessLevel.STAFF) | (
        model_set & Q(resource__access_scope=Resource.AccessScope.STAFF_ONLY)
    )
    on_campus = model_set & Q(resource__access_scope=Resource.AccessScope.ON_CAMPUS_ONLY)

    allowed = impossible
    plan = reader.plan
    if plan is not None and plan.restricted_archive_access:
        allowed |= on_campus

    open_access = (
        Q(resource__acquisition_model=Resource.AcquisitionModel.OPEN_ACCESS)
        & ~staff_block
        & ~on_campus
    )
    if not reader.authenticated:
        open_access &= ~Q(resource__access_scope=Resource.AccessScope.REGISTERED_MEMBERS)
    allowed |= open_access

    if reader.authenticated and plan is not None:
        allowed |= (
            Q(resource__acquisition_model=Resource.AcquisitionModel.SUBSCRIPTION)
            & ~staff_block
            & ~on_campus
        )

    level_rules = (
        _decide_level_q(reader, "resource__access_level")
        & (
            Q(
                resource__acquisition_model__in=[
                    Resource.AcquisitionModel.PURCHASED,
                    Resource.AcquisitionModel.DDA,
                ]
            )
            | Q(resource__acquisition_model="")
        )
        & ~staff_block
        & ~on_campus
    )
    allowed |= level_rules
    return allowed


def openable_objects_q(reader: ReaderContext) -> Q:
    """Digital objects this reader may open: ``decide`` as a filter on DigitalObject.

    Used where a list must not reveal what a reader cannot open, such as search on
    approved transcripts (ILMDAS-180).
    """
    if reader.staff:
        return Q()
    record = _record_level_q(reader)
    # An object's own level only tightens access; when it is blank or the same as
    # the record's level, the record decision is the whole answer.
    own = (
        Q(access_level="")
        | Q(access_level=F("resource__access_level"))
        | _decide_level_q(reader, "access_level")
    )
    return record & own


def can_read(user: Any, resource: Resource) -> AccessDecision:
    """Whether ``user`` (possibly anonymous) may read ``resource``, and why."""
    return decide(reader_context(user), resource)


def access_payload(resource: Resource, decision: AccessDecision) -> dict[str, Any]:
    """The access answer the API sends: the decision, plus the plans that would open it."""
    plans = [] if decision.allowed else unlocking_plans(resource)
    return {
        "can_read": decision.allowed,
        "reason": decision.reason,
        "access_level": resource.access_level,
        "category": resource.category,
        "unlocking_plans": [
            {
                "slug": plan.slug,
                "name": plan.name,
                "price_display": plan.price_display,
                "is_free": plan.is_free,
            }
            for plan in plans
        ],
    }


def unlocking_plans(resource: Resource) -> list[MembershipPlan]:
    """Plans on offer that open this members-only or restricted item, free plans first."""
    plans = MembershipPlan.objects.filter(
        Q(is_active=True) & Q(category__is_active=True)
    ).select_related("category")
    if resource.access_level == Resource.AccessLevel.STAFF or (
        resource.access_scope == Resource.AccessScope.STAFF_ONLY
    ):
        return []
    if resource.access_level == Resource.AccessLevel.RESTRICTED or (
        resource.access_scope == Resource.AccessScope.ON_CAMPUS_ONLY
    ):
        matching = [p for p in plans if p.restricted_archive_access]
    elif resource.acquisition_model == Resource.AcquisitionModel.OPEN_ACCESS:
        # Open access is never behind a plan; members-only scope only needs sign-in.
        return []
    elif resource.acquisition_model == Resource.AcquisitionModel.SUBSCRIPTION:
        matching = list(plans)
    elif resource.access_level == Resource.AccessLevel.MEMBER:
        # covered_subjects is a JSON list; filter in Python so it works on every database.
        subjects = set(resource.subject_codes)
        matching = [p for p in plans if subjects.intersection(p.covered_subjects or [])]
    else:
        return []
    return sorted(matching, key=lambda p: (not p.is_free, p.price, p.sort_order, p.name))
