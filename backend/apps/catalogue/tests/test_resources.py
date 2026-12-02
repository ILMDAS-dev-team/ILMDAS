"""Catalogue resource records: identifiers, validation, edits and permissions (CAT-01)."""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.accounts.constants import (
    ROLE_DIGITAL_ARCHIVIST,
    ROLE_GUEST,
    ROLE_JOURNAL_EDITOR,
    ROLE_LIBRARIAN,
    ROLE_MEMBER,
    ROLE_SYSTEM_ADMINISTRATOR,
)
from apps.accounts.testing import make_user
from apps.audit.models import AuditRecord
from apps.catalogue import services
from apps.catalogue.models import Resource

RESOURCES_URL = "/api/v1/catalogue/resources/"


@pytest.fixture
def librarian(db):
    return make_user("lib1", ROLE_LIBRARIAN)


def _payload(**overrides):
    data = {
        "title": "Rural water systems in Ethiopia",
        "creator": "Chaltu Bekele",
        "resource_type": Resource.ResourceType.EBOOK,
        "publication_date": "2024-05-01",
        "language": "en",
        "ownership": "IQQO collection",
        "category": "Water and sanitation",
        "access_level": Resource.AccessLevel.PUBLIC,
    }
    data.update(overrides)
    return data


def _create(api_client, actor, **overrides):
    api_client.force_authenticate(actor)
    return api_client.post(RESOURCES_URL, _payload(**overrides), format="json")


def _actions() -> list[str]:
    return list(AuditRecord.objects.order_by("id").values_list("action", flat=True))


# ---- Creation and the stable identifier ----


@pytest.mark.django_db
def test_librarian_creates_a_resource_with_a_generated_identifier(api_client, librarian):
    response = _create(api_client, librarian)
    assert response.status_code == 201

    body = response.data
    assert body["identifier"].startswith("RES-")
    assert body["identifier"] != body["id"]
    assert body["title"] == "Rural water systems in Ethiopia"
    assert body["creator"] == "Chaltu Bekele"
    assert body["resource_type"] == "ebook"
    assert body["publication_date"] == "2024-05-01"
    assert body["language"] == "en"
    assert body["ownership"] == "IQQO collection"
    assert body["category"] == "Water and sanitation"
    assert body["access_level"] == "public"

    resource = Resource.objects.get()
    assert resource.identifier == body["identifier"]
    assert resource.created_by == librarian
    assert _actions() == ["catalogue.resource.created"]


@pytest.mark.django_db
def test_only_title_and_resource_type_are_required(api_client, librarian):
    response = _create(
        api_client,
        librarian,
        creator="",
        publication_date=None,
        language="",
        ownership="",
        category="",
    )
    assert response.status_code == 201
    assert response.data["access_level"] == Resource.AccessLevel.PUBLIC


@pytest.mark.django_db
def test_bibliographic_resource_type_is_accepted(api_client, librarian):
    response = _create(
        api_client, librarian, resource_type=Resource.ResourceType.BOOK, title="A printed book"
    )
    assert response.status_code == 201
    assert response.data["resource_type"] == "book"


@pytest.mark.django_db
def test_resource_identifiers_are_unique(api_client, librarian):
    first = _create(api_client, librarian).data["identifier"]
    second = _create(api_client, librarian, title="Another resource").data["identifier"]
    assert first != second
    assert Resource.objects.values_list("identifier", flat=True).distinct().count() == 2


@pytest.mark.django_db
def test_a_removed_identifier_is_not_reused(api_client, librarian):
    first = _create(api_client, librarian).data["identifier"]
    Resource.objects.filter(identifier=first).delete()
    second = _create(api_client, librarian).data["identifier"]
    assert second != first


@pytest.mark.django_db
def test_client_cannot_choose_the_identifier(api_client, librarian):
    response = _create(api_client, librarian, identifier="HACK-1", id=99)
    assert response.status_code == 201
    assert response.data["identifier"] != "HACK-1"
    assert response.data["id"] != 99
    assert Resource.objects.get().identifier == response.data["identifier"]


@pytest.mark.django_db
def test_identifier_collision_is_retried(api_client, librarian, monkeypatch):
    existing = services.create_resource(_payload(), actor=librarian)
    real_identifier = services.new_resource_identifier
    calls = {"count": 0}

    def identifier():
        calls["count"] += 1
        if calls["count"] == 1:
            return existing.identifier
        return real_identifier()

    monkeypatch.setattr(services, "new_resource_identifier", identifier)
    response = _create(api_client, librarian, title="A different resource")
    assert response.status_code == 201
    assert response.data["identifier"] != existing.identifier
    assert calls["count"] == 2


# ---- Validation ----


@pytest.mark.django_db
@pytest.mark.parametrize(
    "overrides",
    [
        {"title": ""},
        {"title": "   "},
        {"resource_type": ""},
        {"resource_type": "bogus"},
        {"access_level": "bogus"},
        {"publication_date": "not-a-date"},
    ],
)
def test_required_and_invalid_fields_are_rejected(api_client, librarian, overrides):
    response = _create(api_client, librarian, **overrides)
    assert response.status_code == 400
    assert Resource.objects.count() == 0


# ---- Editing ----


@pytest.mark.django_db
def test_edit_changes_fields_but_keeps_the_identifier(api_client, librarian):
    created = _create(api_client, librarian).data
    api_client.force_authenticate(librarian)
    response = api_client.patch(
        f"{RESOURCES_URL}{created['id']}/",
        {
            "title": "Rural water systems in Ethiopia (2nd edition)",
            "creator": "Chaltu B. Bekele",
            "resource_type": Resource.ResourceType.JOURNAL,
            "access_level": Resource.AccessLevel.MEMBER,
        },
        format="json",
    )
    assert response.status_code == 200
    assert response.data["identifier"] == created["identifier"]
    assert response.data["title"] == "Rural water systems in Ethiopia (2nd edition)"
    assert response.data["resource_type"] == "journal"
    assert response.data["access_level"] == "member"

    stored = Resource.objects.get(pk=created["id"])
    assert stored.identifier == created["identifier"]
    assert stored.title == "Rural water systems in Ethiopia (2nd edition)"
    assert _actions() == ["catalogue.resource.created", "catalogue.resource.updated"]


@pytest.mark.django_db
def test_update_ignores_attempts_to_change_the_identifier(api_client, librarian):
    created = _create(api_client, librarian).data
    api_client.force_authenticate(librarian)
    response = api_client.patch(
        f"{RESOURCES_URL}{created['id']}/", {"identifier": "HACK"}, format="json"
    )
    assert response.status_code == 200
    assert response.data["identifier"] == created["identifier"]
    assert Resource.objects.get(pk=created["id"]).identifier == created["identifier"]


@pytest.mark.django_db
def test_model_refuses_to_change_the_identifier(librarian):
    resource = services.create_resource(_payload(), actor=librarian)
    resource.identifier = "RES-OTHER"
    with pytest.raises(ValidationError):
        resource.save()


# ---- Viewing ----


@pytest.mark.django_db
def test_authorized_staff_view_the_resource_list_and_detail(api_client, librarian):
    created = _create(api_client, librarian).data

    listing = api_client.get(RESOURCES_URL)
    assert listing.status_code == 200
    assert listing.data[0]["identifier"] == created["identifier"]

    detail = api_client.get(f"{RESOURCES_URL}{created['id']}/")
    assert detail.status_code == 200
    assert detail.data["identifier"] == created["identifier"]
    assert detail.data["title"] == created["title"]


@pytest.mark.django_db
def test_resources_cannot_be_deleted_through_the_api(api_client, librarian):
    created = _create(api_client, librarian).data
    api_client.force_authenticate(librarian)
    response = api_client.delete(f"{RESOURCES_URL}{created['id']}/")
    assert response.status_code == 405
    assert Resource.objects.filter(pk=created["id"]).exists()


# ---- Permissions ----


@pytest.mark.django_db
@pytest.mark.parametrize(
    "roles",
    [
        (ROLE_GUEST,),
        (ROLE_MEMBER,),
        (ROLE_JOURNAL_EDITOR,),
        (),
    ],
)
def test_unauthorized_roles_cannot_create_resources(api_client, roles):
    api_client.force_authenticate(make_user("someone", *roles))
    response = api_client.post(RESOURCES_URL, _payload(), format="json")
    assert response.status_code == 403
    assert Resource.objects.count() == 0


@pytest.mark.django_db
def test_anonymous_cannot_create_resources(api_client):
    response = api_client.post(RESOURCES_URL, _payload(), format="json")
    assert response.status_code in (401, 403)
    assert Resource.objects.count() == 0


@pytest.mark.django_db
@pytest.mark.parametrize(
    "roles", [(ROLE_LIBRARIAN,), (ROLE_DIGITAL_ARCHIVIST,), (ROLE_SYSTEM_ADMINISTRATOR,)]
)
def test_catalogue_roles_can_create_resources(api_client, roles):
    response = _create(api_client, make_user("staff", *roles))
    assert response.status_code == 201


@pytest.mark.django_db
def test_unauthorized_member_cannot_edit_a_resource(api_client, librarian):
    created = _create(api_client, librarian).data
    api_client.force_authenticate(make_user("nosy", ROLE_MEMBER))
    response = api_client.patch(
        f"{RESOURCES_URL}{created['id']}/", {"title": "Changed"}, format="json"
    )
    assert response.status_code == 403
    assert Resource.objects.get(pk=created["id"]).title == "Rural water systems in Ethiopia"


@pytest.mark.django_db
def test_unauthorized_roles_cannot_view_resources(api_client, librarian):
    _create(api_client, librarian)
    api_client.force_authenticate(make_user("guest", ROLE_GUEST))
    assert api_client.get(RESOURCES_URL).status_code == 403
