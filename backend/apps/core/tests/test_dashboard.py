"""The staff dashboard's live aggregate figures (ILMDAS-559)."""

from __future__ import annotations

import pytest

from apps.accounts.constants import (
    ROLE_GUEST,
    ROLE_JOURNAL_EDITOR,
    ROLE_LIBRARIAN,
    ROLE_MEMBER,
    ROLE_SYSTEM_ADMINISTRATOR,
)
from apps.accounts.testing import make_user
from apps.catalogue.models import Resource
from apps.membership.models import Member, MemberCategory, MemberStatus

DASHBOARD_URL = "/api/v1/dashboard/"


def _resource(identifier: str, resource_type: Resource.ResourceType) -> Resource:
    return Resource.objects.create(
        identifier=identifier,
        title=f"Sample {identifier}",
        resource_type=resource_type,
    )


def _member(username: str, status: MemberStatus, number: int) -> Member:
    category = MemberCategory.objects.create(code=f"category-{number}", name=f"Category {number}")
    user = make_user(username)
    return Member.objects.create(
        member_number=f"MBR-{number:04d}",
        digital_id=f"digital-{number:04d}",
        first_name="Test",
        last_name="Member",
        category=category,
        status=status,
        user=user,
    )


@pytest.fixture
def member_statuses(db):
    # Migration 0005 already seeds the system statuses in the test database.
    active, _ = MemberStatus.objects.get_or_create(
        code="active",
        defaults={"name": "Active", "counts_as_active": True, "sort_order": 10},
    )
    suspended, _ = MemberStatus.objects.get_or_create(
        code="suspended",
        defaults={"name": "Suspended", "counts_as_active": False, "sort_order": 20},
    )
    return active, suspended


@pytest.mark.django_db
def test_dashboard_is_available_to_every_staff_role(api_client):
    actor = make_user("editor", ROLE_JOURNAL_EDITOR, ROLE_GUEST)
    api_client.force_authenticate(actor)

    response = api_client.get(DASHBOARD_URL)

    assert response.status_code == 200
    assert response.data["catalogue"]["total"] == 0
    assert response.data["membership"]["total"] == 0
    assert response.data["circulation"]["recorded"] is False


@pytest.mark.django_db
def test_dashboard_refuses_members_and_guests(api_client):
    actor = make_user("reader", ROLE_MEMBER)
    api_client.force_authenticate(actor)

    assert api_client.get(DASHBOARD_URL).status_code == 403


@pytest.mark.django_db
def test_dashboard_requires_authentication(api_client):
    assert api_client.get(DASHBOARD_URL).status_code in (401, 403)


@pytest.mark.django_db
def test_dashboard_reports_live_catalogue_and_membership_totals(api_client, member_statuses):
    actor = make_user("librarian", ROLE_LIBRARIAN, ROLE_SYSTEM_ADMINISTRATOR)
    api_client.force_authenticate(actor)

    published = _resource("RES-001", Resource.ResourceType.EBOOK)
    published.status = Resource.ResourceStatus.PUBLISHED
    published.save(update_fields=["status"])
    _resource("RES-002", Resource.ResourceType.BOOK)
    _resource("RES-003", Resource.ResourceType.VIDEO)
    _resource("RES-004", Resource.ResourceType.AUDIO)
    _resource("RES-005", Resource.ResourceType.MANUSCRIPT)

    active, suspended = member_statuses
    _member("active-member", active, 1)
    _member("second-active-member", active, 2)
    _member("suspended-member", suspended, 3)

    response = api_client.get(DASHBOARD_URL)
    assert response.status_code == 200

    catalogue = response.data["catalogue"]
    assert catalogue["total"] == 5
    assert catalogue["published"] == 1
    assert catalogue["drafts"] == 4
    assert {item["key"]: item["count"] for item in catalogue["formats"]} == {
        "books": 2,
        "video": 1,
        "audio": 1,
        "journals": 0,
        "archives": 1,
    }
    # Everything was just created, so the latest month carries the live additions.
    assert catalogue["monthly"][-1]["books"] == 2
    assert catalogue["monthly"][-1]["archives"] == 1
    assert catalogue["books_added_last_six_months"] == 2

    membership = response.data["membership"]
    assert membership["total"] == 3
    assert membership["active"] == 2
    assert membership["new_last_six_months"] == 3
    assert {item["code"]: item["count"] for item in membership["statuses"]} == {
        "active": 2,
        "suspended": 1,
        "inactive": 0,
    }

    circulation = response.data["circulation"]
    assert circulation["recorded"] is False
    assert circulation["loans"] == 0
    assert len(circulation["monthly"]) == 6
