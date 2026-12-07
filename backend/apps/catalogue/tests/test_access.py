"""Who may read a catalogue resource (ILMDAS-547).

Public books are free for everyone. Members-only books open with a current plan that
covers their subject, and close again when the plan ends or the member is suspended.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest

from apps.accounts.constants import ROLE_LIBRARIAN
from apps.accounts.testing import make_user
from apps.catalogue.access import can_read
from apps.catalogue.models import Resource
from apps.membership import services
from apps.membership.models import MemberCategory, MembershipSubscription, MemberStatusCode
from apps.membership.testing import make_plan

_counter = iter(range(1, 10_000))


def _resource(
    *,
    access_level: str = Resource.AccessLevel.MEMBER,
    category: str = Resource.Category.HISTORY,
    status: str = Resource.ResourceStatus.PUBLISHED,
) -> Resource:
    return Resource.objects.create(
        identifier=f"RES-TEST-{next(_counter):05d}",
        title="A book",
        resource_type=Resource.ResourceType.EBOOK,
        category=category,
        access_level=access_level,
        status=status,
    )


def _url(resource: Resource) -> str:
    return f"/api/v1/catalogue/resources/{resource.pk}/access/"


@pytest.fixture
def librarian(db):
    return make_user("lib1", ROLE_LIBRARIAN)


@pytest.fixture
def history_plan(db):
    return make_plan(
        name="History reader",
        slug="history-reader",
        price=Decimal("250.00"),
        duration_months=12,
        covered_subjects=[Resource.Category.HISTORY],
    )


@pytest.fixture
def member(db, history_plan, librarian):
    user = make_user("reader1", email="reader@example.org")
    membership_request = services.create_request(user, history_plan)
    services.record_payment(membership_request, actor=librarian, method="cash", reference="R-1")
    services.approve(membership_request, actor=librarian)
    return user


def _expire(user) -> None:
    last = MembershipSubscription.objects.filter(user=user).latest("ends_at")
    services.expire_memberships(now=last.ends_at + timedelta(seconds=1))


# ---- Public books are free for everyone ----


@pytest.mark.django_db
def test_public_book_is_readable_by_anyone(api_client, member, librarian):
    book = _resource(access_level=Resource.AccessLevel.PUBLIC)
    response = api_client.get(_url(book))
    assert response.status_code == 200
    assert response.data["can_read"] is True
    assert response.data["reason"] == "public"

    guest = make_user("guest1")
    assert can_read(guest, book).allowed is True
    _expire(member)
    assert can_read(member, book).allowed is True  # an expired member keeps free books


@pytest.mark.django_db
def test_suspended_member_keeps_public_books(member, librarian):
    services.update_member(
        member.member_profile, {"status": MemberStatusCode.SUSPENDED}, actor=librarian
    )
    assert can_read(member, _resource(access_level=Resource.AccessLevel.PUBLIC)).allowed


# ---- Members-only books follow the plan's subjects ----


@pytest.mark.django_db
def test_member_reads_members_only_books_in_their_plans_subjects(api_client, member):
    book = _resource(category=Resource.Category.HISTORY)
    api_client.force_authenticate(member)
    response = api_client.get(_url(book))
    assert response.data["can_read"] is True
    assert response.data["reason"] == "plan"
    assert response.data["unlocking_plans"] == []


@pytest.mark.django_db
def test_member_cannot_read_members_only_books_outside_their_plan(member):
    decision = can_read(member, _resource(category=Resource.Category.SCIENCE))
    assert (decision.allowed, decision.reason) == (False, "not_in_plan")


@pytest.mark.django_db
def test_expired_member_loses_members_only_books_and_is_offered_plans(
    api_client, member, history_plan
):
    free = make_plan(
        name="Free history",
        slug="free-history",
        price=Decimal("0"),
        duration_months=1,
        covered_subjects=[Resource.Category.HISTORY],
    )
    book = _resource(category=Resource.Category.HISTORY)
    _expire(member)

    api_client.force_authenticate(member)
    response = api_client.get(_url(book))
    assert response.data["can_read"] is False
    assert response.data["reason"] == "no_membership"
    # Free plans first, then the plan they had.
    assert [p["slug"] for p in response.data["unlocking_plans"]] == [free.slug, history_plan.slug]
    assert response.data["unlocking_plans"][0]["is_free"] is True


@pytest.mark.django_db
def test_suspended_member_cannot_read_members_only_books(member, librarian):
    services.update_member(
        member.member_profile, {"status": MemberStatusCode.SUSPENDED}, actor=librarian
    )
    decision = can_read(member, _resource(category=Resource.Category.HISTORY))
    assert (decision.allowed, decision.reason) == (False, "no_membership")


@pytest.mark.django_db
def test_anonymous_visitor_is_asked_to_sign_in_for_members_only_books(api_client, history_plan):
    response = api_client.get(_url(_resource()))
    assert response.data["can_read"] is False
    assert response.data["reason"] == "sign_in"
    assert [p["slug"] for p in response.data["unlocking_plans"]] == [history_plan.slug]


@pytest.mark.django_db
def test_unlocking_plans_leave_out_retired_plans_and_categories(api_client, history_plan):
    retired_plan = make_plan(
        name="Old",
        slug="old",
        price=Decimal("5"),
        duration_months=1,
        covered_subjects=[Resource.Category.HISTORY],
        is_active=False,
    )
    in_retired_category = make_plan(
        name="Closed",
        slug="closed",
        price=Decimal("5"),
        duration_months=1,
        covered_subjects=[Resource.Category.HISTORY],
    )
    MemberCategory.objects.filter(pk=in_retired_category.category_id).update(is_active=False)

    slugs = [p["slug"] for p in api_client.get(_url(_resource())).data["unlocking_plans"]]
    assert slugs == [history_plan.slug]
    assert retired_plan.slug not in slugs


# ---- Staff-only, restricted and draft resources ----


@pytest.mark.django_db
def test_staff_only_items_are_for_catalogue_staff(member, librarian):
    book = _resource(access_level=Resource.AccessLevel.STAFF)
    decision = can_read(member, book)
    assert (decision.allowed, decision.reason) == (False, "staff_only")
    assert can_read(librarian, book).allowed is True


@pytest.mark.django_db
def test_restricted_items_need_a_plan_with_restricted_archive_access(api_client, member, librarian):
    item = _resource(access_level=Resource.AccessLevel.RESTRICTED)
    archive_plan = make_plan(
        name="Researcher",
        slug="researcher",
        price=Decimal("900"),
        duration_months=6,
        restricted_archive_access=True,
    )
    decision = can_read(member, item)  # the history plan has no restricted access
    assert (decision.allowed, decision.reason) == (False, "not_in_plan")
    api_client.force_authenticate(member)
    offered = api_client.get(_url(item)).data["unlocking_plans"]
    assert [p["slug"] for p in offered] == [archive_plan.slug]
    assert can_read(librarian, item).allowed is True


@pytest.mark.django_db
def test_member_with_restricted_archive_access_reads_restricted_items(librarian):
    plan = make_plan(
        name="Researcher",
        slug="researcher",
        price=Decimal("900"),
        duration_months=6,
        restricted_archive_access=True,
    )
    user = make_user("researcher1", email="researcher@example.org")
    membership_request = services.create_request(user, plan)
    services.record_payment(membership_request, actor=librarian, method="cash", reference="R-2")
    services.approve(membership_request, actor=librarian)

    decision = can_read(user, _resource(access_level=Resource.AccessLevel.RESTRICTED))
    assert (decision.allowed, decision.reason) == (True, "plan")
    _expire(user)
    assert can_read(user, _resource(access_level=Resource.AccessLevel.RESTRICTED)).allowed is False


@pytest.mark.django_db
def test_drafts_are_hidden_from_everyone_but_staff(api_client, member, librarian):
    draft = _resource(
        access_level=Resource.AccessLevel.PUBLIC, status=Resource.ResourceStatus.DRAFT
    )
    assert api_client.get(_url(draft)).status_code == 404
    api_client.force_authenticate(member)
    assert api_client.get(_url(draft)).status_code == 404
    api_client.force_authenticate(librarian)
    assert api_client.get(_url(draft)).data["can_read"] is True


@pytest.mark.django_db
def test_unknown_resource_is_404(api_client):
    assert api_client.get("/api/v1/catalogue/resources/999999/access/").status_code == 404
