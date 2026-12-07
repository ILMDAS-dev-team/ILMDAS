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
METADATA_URL = f"{RESOURCES_URL}metadata/"


@pytest.fixture
def librarian(db):
    return make_user("lib1", ROLE_LIBRARIAN)


def _payload(**overrides):
    data = {
        "title": "Rural water systems in Ethiopia",
        "creator": "Chaltu Bekele",
        "resource_type": Resource.ResourceType.EBOOK,
        "publication_date": "2024-05-01",
        "language": Resource.Language.ENGLISH,
        "ownership": Resource.Ownership.LIBRARY,
        "category": Resource.Category.SOCIAL_SCIENCES,
        "access_level": Resource.AccessLevel.PUBLIC,
    }
    data.update(overrides)
    return data


def _full_payload(**overrides):
    """Complete payload with all bibliographic fields."""
    data = {
        "title": "Complete Bibliographic Record",
        "subtitle": "A Comprehensive Study",
        "creator": "Primary Author",
        "resource_type": Resource.ResourceType.BOOK,
        "edition": "2nd",
        "publication_date": "2023",
        "publisher": "Test Publisher",
        "place_of_publication": "Addis Ababa",
        "isbn_issn": "978-1234567890",
        "language": Resource.Language.ENGLISH,
        "ownership": Resource.Ownership.LIBRARY,
        "category": Resource.Category.SCIENCE,
        "access_level": Resource.AccessLevel.PUBLIC,
        "number_of_pages": 350,
        "physical_format": "Hardcover",
        "dimensions": "24 x 16 cm",
        "illustrations": "Figures, tables",
        "accompanying_materials": "CD-ROM",
        "ddc_classification": "500.23",
        "ddc_description": "Natural sciences - General",
        "abstract_description": "This is an abstract.",
        "notes": "Internal notes.",
        "keywords": "science, research, Ethiopia",
    }
    data.update(overrides)
    return data


def _create(api_client, actor, **overrides):
    api_client.force_authenticate(actor)
    return api_client.post(RESOURCES_URL, _payload(**overrides), format="json")


def _create_full(api_client, actor, **overrides):
    api_client.force_authenticate(actor)
    return api_client.post(RESOURCES_URL, _full_payload(**overrides), format="json")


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
    assert body["resource_type_label"] == "E-book"
    assert body["publication_date"] == "2024-05-01"
    assert body["language"] == "en"
    assert body["language_label"] == "English"
    assert body["ownership"] == "library"
    assert body["ownership_label"] == "Library owned"
    assert body["category"] == "social_sciences"
    assert body["category_label"] == "Social sciences"
    assert body["access_level"] == "public"
    assert body["access_level_label"] == "Public"
    assert body["status"] == "draft"
    assert body["status_label"] == "Draft"
    assert body["published_at"] is None
    assert body["created_by_name"] == "lib1"

    resource = Resource.objects.get()
    assert resource.identifier == body["identifier"]
    assert resource.created_by == librarian
    assert _actions() == ["catalogue.resource.created"]


@pytest.mark.django_db
def test_creation_records_the_actor_and_timestamps(api_client, librarian):
    body = _create(api_client, librarian).data

    assert body["created_by"] == librarian.pk
    assert body["created_by_name"] == "lib1"
    assert body["updated_by"] == librarian.pk
    assert body["updated_by_name"] == "lib1"
    assert body["created_at"]
    assert body["updated_at"]

    stored = Resource.objects.get(pk=body["id"])
    assert stored.created_by == librarian
    assert stored.updated_by == librarian
    assert stored.created_at is not None
    assert stored.updated_at is not None


@pytest.mark.django_db
def test_update_records_the_editor_and_keeps_the_creator(api_client, librarian):
    created = _create(api_client, librarian).data
    editor = make_user("editor1", ROLE_LIBRARIAN)
    api_client.force_authenticate(editor)

    response = api_client.patch(
        f"{RESOURCES_URL}{created['id']}/", {"title": "Revised title"}, format="json"
    )

    assert response.status_code == 200
    assert response.data["created_by"] == librarian.pk
    assert response.data["created_by_name"] == "lib1"
    assert response.data["updated_by"] == editor.pk
    assert response.data["updated_by_name"] == "editor1"

    stored = Resource.objects.get(pk=created["id"])
    assert stored.created_by == librarian
    assert stored.updated_by == editor
    assert stored.updated_at >= stored.created_at


@pytest.mark.django_db
def test_publish_records_the_responsible_account(api_client, librarian):
    created = _create(api_client, librarian).data
    publisher = make_user("publisher1", ROLE_LIBRARIAN)
    api_client.force_authenticate(publisher)

    response = api_client.post(f"{RESOURCES_URL}{created['id']}/publish/")

    assert response.status_code == 200
    assert response.data["updated_by"] == publisher.pk
    assert response.data["updated_by_name"] == "publisher1"

    stored = Resource.objects.get(pk=created["id"])
    assert stored.created_by == librarian
    assert stored.updated_by == publisher


@pytest.mark.django_db
def test_clients_cannot_set_the_actor_or_timestamps(api_client, librarian):
    other = make_user("other1", ROLE_LIBRARIAN)
    response = _create(
        api_client,
        librarian,
        created_by=other.pk,
        updated_by=other.pk,
        created_at="2020-01-01T00:00:00Z",
        updated_at="2020-01-01T00:00:00Z",
    )

    assert response.status_code == 201
    body = response.data
    assert body["created_by"] == librarian.pk
    assert body["updated_by"] == librarian.pk
    assert body["created_at"] != "2020-01-01T00:00:00Z"
    assert body["updated_at"] != "2020-01-01T00:00:00Z"


@pytest.mark.django_db
def test_only_title_and_resource_type_are_required(api_client, librarian):
    response = _create(
        api_client,
        librarian,
        creator="",
        publication_date="",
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
        {"publication_date": "2024-13"},
        {"publication_date": "2024-02-30"},
        {"language": "fr"},
        {"ownership": "borrowed"},
        {"category": "bogus"},
    ],
)
def test_required_and_invalid_fields_are_rejected(api_client, librarian, overrides):
    response = _create(api_client, librarian, **overrides)
    assert response.status_code == 400
    assert Resource.objects.count() == 0


@pytest.mark.django_db
@pytest.mark.parametrize("publication_date", ["2024", "2024-05", "2024-05-01", ""])
def test_partial_publication_dates_are_accepted(api_client, librarian, publication_date):
    response = _create(api_client, librarian, publication_date=publication_date)
    assert response.status_code == 201
    assert response.data["publication_date"] == publication_date


# ---- DDC Classification Validation ----


@pytest.mark.django_db
@pytest.mark.parametrize("ddc", ["900", "963.04", "025.431", "000", "999.999"])
def test_valid_ddc_classification_accepted(api_client, librarian, ddc):
    response = _create_full(api_client, librarian, ddc_classification=ddc, title=f"DDC {ddc}")
    assert response.status_code == 201
    assert response.data["ddc_classification"] == ddc


@pytest.mark.django_db
@pytest.mark.parametrize("ddc", ["abc", "12", "1234", "900.", ".123", "900..123", "900.abc"])
def test_invalid_ddc_classification_rejected(api_client, librarian, ddc):
    response = _create_full(api_client, librarian, ddc_classification=ddc, title=f"DDC {ddc}")
    assert response.status_code == 400
    assert "ddc_classification" in response.data.get("errors", response.data)


@pytest.mark.django_db
def test_empty_ddc_classification_accepted(api_client, librarian):
    response = _create_full(api_client, librarian, ddc_classification="", title="No DDC")
    assert response.status_code == 201
    assert response.data["ddc_classification"] == ""


# ---- Extended Fields Creation ----


@pytest.mark.django_db
def test_create_resource_with_all_bibliographic_fields(api_client, librarian):
    response = _create_full(api_client, librarian)
    assert response.status_code == 201

    body = response.data
    assert body["title"] == "Complete Bibliographic Record"
    assert body["subtitle"] == "A Comprehensive Study"
    assert body["creator"] == "Primary Author"
    assert body["edition"] == "2nd"
    assert body["publication_date"] == "2023"
    assert body["publisher"] == "Test Publisher"
    assert body["place_of_publication"] == "Addis Ababa"
    assert body["isbn_issn"] == "978-1234567890"
    assert body["language"] == "en"
    assert body["ownership"] == "library"
    assert body["category"] == "science"
    assert body["access_level"] == "public"
    assert body["number_of_pages"] == 350
    assert body["physical_format"] == "Hardcover"
    assert body["dimensions"] == "24 x 16 cm"
    assert body["illustrations"] == "Figures, tables"
    assert body["accompanying_materials"] == "CD-ROM"
    assert body["ddc_classification"] == "500.23"
    assert body["ddc_description"] == "Natural sciences - General"
    assert body["abstract_description"] == "This is an abstract."
    assert body["notes"] == "Internal notes."
    assert body["keywords"] == "science, research, Ethiopia"


@pytest.mark.django_db
def test_create_resource_with_optional_fields_omitted(api_client, librarian):
    response = _create(api_client, librarian)
    assert response.status_code == 201

    body = response.data
    assert body["subtitle"] == ""
    assert body["edition"] == ""
    assert body["publisher"] == ""
    assert body["place_of_publication"] == ""
    assert body["isbn_issn"] == ""
    assert body["number_of_pages"] is None
    assert body["physical_format"] == ""
    assert body["dimensions"] == ""
    assert body["illustrations"] == ""
    assert body["accompanying_materials"] == ""
    assert body["ddc_classification"] == ""
    assert body["ddc_description"] == ""
    assert body["abstract_description"] == ""
    assert body["notes"] == ""
    assert body["keywords"] == ""


# ---- Editing Extended Fields ----


@pytest.mark.django_db
def test_edit_extended_fields_keeps_identifier(api_client, librarian):
    created = _create_full(api_client, librarian).data
    api_client.force_authenticate(librarian)
    response = api_client.patch(
        f"{RESOURCES_URL}{created['id']}/",
        {
            "subtitle": "Updated Subtitle",
            "edition": "3rd",
            "publisher": "New Publisher",
            "place_of_publication": "Finfinne",
            "isbn_issn": "978-0987654321",
            "number_of_pages": 400,
            "physical_format": "Paperback",
            "dimensions": "21 x 14 cm",
            "illustrations": "Photos",
            "accompanying_materials": "DVD",
            "ddc_classification": "600.15",
            "ddc_description": "Technology - General",
            "abstract_description": "Updated abstract.",
            "notes": "Updated notes.",
            "keywords": "updated, keywords",
        },
        format="json",
    )
    assert response.status_code == 200
    assert response.data["identifier"] == created["identifier"]
    assert response.data["subtitle"] == "Updated Subtitle"
    assert response.data["edition"] == "3rd"
    assert response.data["publisher"] == "New Publisher"
    assert response.data["place_of_publication"] == "Finfinne"
    assert response.data["isbn_issn"] == "978-0987654321"
    assert response.data["number_of_pages"] == 400
    assert response.data["physical_format"] == "Paperback"
    assert response.data["dimensions"] == "21 x 14 cm"
    assert response.data["illustrations"] == "Photos"
    assert response.data["accompanying_materials"] == "DVD"
    assert response.data["ddc_classification"] == "600.15"
    assert response.data["ddc_description"] == "Technology - General"
    assert response.data["abstract_description"] == "Updated abstract."
    assert response.data["notes"] == "Updated notes."
    assert response.data["keywords"] == "updated, keywords"

    stored = Resource.objects.get(pk=created["id"])
    assert stored.identifier == created["identifier"]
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


# ---- Publishing ----


@pytest.mark.django_db
def test_publish_marks_the_resource_published_without_changing_the_identifier(
    api_client, librarian
):
    created = _create(api_client, librarian).data
    api_client.force_authenticate(librarian)
    response = api_client.post(f"{RESOURCES_URL}{created['id']}/publish/")

    assert response.status_code == 200
    assert response.data["identifier"] == created["identifier"]
    assert response.data["status"] == "published"
    assert response.data["status_label"] == "Published"
    assert response.data["published_at"] is not None

    stored = Resource.objects.get(pk=created["id"])
    assert stored.status == Resource.ResourceStatus.PUBLISHED
    assert stored.published_at is not None
    assert _actions() == ["catalogue.resource.created", "catalogue.resource.published"]


@pytest.mark.django_db
def test_publishing_is_idempotent(api_client, librarian):
    created = _create(api_client, librarian).data
    api_client.force_authenticate(librarian)

    first = api_client.post(f"{RESOURCES_URL}{created['id']}/publish/")
    second = api_client.post(f"{RESOURCES_URL}{created['id']}/publish/")

    assert first.status_code == second.status_code == 200
    assert first.data["published_at"] == second.data["published_at"]
    assert _actions() == ["catalogue.resource.created", "catalogue.resource.published"]


@pytest.mark.django_db
def test_editing_a_published_resource_keeps_it_published(api_client, librarian):
    created = _create(api_client, librarian).data
    api_client.force_authenticate(librarian)
    api_client.post(f"{RESOURCES_URL}{created['id']}/publish/")

    response = api_client.patch(
        f"{RESOURCES_URL}{created['id']}/", {"title": "Updated title"}, format="json"
    )
    assert response.status_code == 200
    assert response.data["status"] == "published"


@pytest.mark.django_db
def test_members_cannot_publish(api_client, librarian):
    created = _create(api_client, librarian).data
    api_client.force_authenticate(make_user("nosy", ROLE_MEMBER))
    response = api_client.post(f"{RESOURCES_URL}{created['id']}/publish/")
    assert response.status_code == 403
    assert Resource.objects.get(pk=created["id"]).status == Resource.ResourceStatus.DRAFT


# ---- Archived Status ----


@pytest.mark.django_db
def test_archived_status_in_metadata(api_client, librarian):
    api_client.force_authenticate(librarian)
    response = api_client.get(METADATA_URL)
    assert response.status_code == 200
    body = response.data
    assert {"value": "archived", "label": "Archived"} in body["statuses"]


@pytest.mark.django_db
def test_resource_can_be_archived_by_staff(api_client, librarian):
    created = _create(api_client, librarian).data
    api_client.force_authenticate(librarian)
    api_client.post(f"{RESOURCES_URL}{created['id']}/publish/")

    # Archive the resource via direct model update (status is read-only in API)
    resource = Resource.objects.get(pk=created["id"])
    resource.status = Resource.ResourceStatus.ARCHIVED
    resource.updated_by = librarian
    resource.save()

    response = api_client.get(f"{RESOURCES_URL}{created['id']}/")
    assert response.status_code == 200
    assert response.data["status"] == "archived"
    assert response.data["status_label"] == "Archived"


# ---- Metadata ----


@pytest.mark.django_db
def test_metadata_exposes_the_form_vocabulary(api_client, librarian):
    api_client.force_authenticate(librarian)
    response = api_client.get(METADATA_URL)

    assert response.status_code == 200
    body = response.data
    assert {"value": "ebook", "label": "E-book"} in body["resource_types"]
    assert {"value": "public", "label": "Public"} in body["access_levels"]
    assert {"value": "om", "label": "Afaan Oromoo"} in body["languages"]
    assert {"value": "library", "label": "Library owned"} in body["ownerships"]
    assert {"value": "history", "label": "History"} in body["categories"]
    assert {"value": "draft", "label": "Draft"} in body["statuses"]


@pytest.mark.django_db
def test_members_cannot_read_metadata(api_client):
    api_client.force_authenticate(make_user("nosy", ROLE_MEMBER))
    assert api_client.get(METADATA_URL).status_code == 403


# ---- Viewing ----


@pytest.mark.django_db
def test_authorized_staff_view_the_resource_list_and_detail(api_client, librarian):
    created = _create(api_client, librarian).data

    listing = api_client.get(RESOURCES_URL)
    assert listing.status_code == 200
    assert listing.data["results"][0]["identifier"] == created["identifier"]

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


# ---- Search, Filtering, Sorting, Pagination ----


@pytest.mark.django_db
def test_search_by_title(api_client, librarian):
    _create_full(api_client, librarian, title="Ethiopian History", subtitle="Ancient Times")
    _create_full(api_client, librarian, title="Ethiopian Geography", subtitle="Modern Landscapes")
    _create_full(api_client, librarian, title="Kenyan History", subtitle="Different Country")

    response = api_client.get(f"{RESOURCES_URL}?search=Ethiopian")
    assert response.status_code == 200
    assert len(response.data["results"]) == 2
    titles = [r["title"] for r in response.data["results"]]
    assert "Ethiopian History" in titles
    assert "Ethiopian Geography" in titles


@pytest.mark.django_db
def test_search_by_creator(api_client, librarian):
    _create_full(api_client, librarian, creator="Author One", title="Book One")
    _create_full(api_client, librarian, creator="Author Two", title="Book Two")
    _create_full(api_client, librarian, creator="Author One", title="Book Three")

    response = api_client.get(f"{RESOURCES_URL}?search=Author One")
    assert response.status_code == 200
    assert len(response.data["results"]) == 2
    titles = [r["title"] for r in response.data["results"]]
    assert "Book One" in titles
    assert "Book Three" in titles


@pytest.mark.django_db
def test_search_by_isbn(api_client, librarian):
    _create_full(api_client, librarian, isbn_issn="978-1111111111", title="Book One")
    _create_full(api_client, librarian, isbn_issn="978-2222222222", title="Book Two")

    response = api_client.get(f"{RESOURCES_URL}?search=978-1111111111")
    assert response.status_code == 200
    assert len(response.data["results"]) == 1
    assert response.data["results"][0]["title"] == "Book One"


@pytest.mark.django_db
def test_search_by_ddc_classification(api_client, librarian):
    _create_full(api_client, librarian, ddc_classification="900", title="History Book")
    _create_full(api_client, librarian, ddc_classification="500", title="Science Book")

    response = api_client.get(f"{RESOURCES_URL}?search=900")
    assert response.status_code == 200
    assert len(response.data["results"]) == 1
    assert response.data["results"][0]["title"] == "History Book"


@pytest.mark.django_db
def test_filter_by_resource_type(api_client, librarian):
    _create_full(api_client, librarian, resource_type=Resource.ResourceType.BOOK, title="Book")
    _create_full(api_client, librarian, resource_type=Resource.ResourceType.EBOOK, title="E-book")
    _create_full(
        api_client, librarian, resource_type=Resource.ResourceType.JOURNAL, title="Journal"
    )

    response = api_client.get(f"{RESOURCES_URL}?resource_type=book")
    assert response.status_code == 200
    assert len(response.data["results"]) == 1
    assert response.data["results"][0]["resource_type"] == "book"


@pytest.mark.django_db
def test_filter_by_publication_year(api_client, librarian):
    _create_full(api_client, librarian, publication_date="2023", title="2023 Book")
    _create_full(api_client, librarian, publication_date="2024-01-15", title="2024 Book")
    _create_full(api_client, librarian, publication_date="2024-06", title="2024 Mid Year")

    response = api_client.get(f"{RESOURCES_URL}?publication_year=2024")
    assert response.status_code == 200
    assert len(response.data["results"]) == 2
    titles = [r["title"] for r in response.data["results"]]
    assert "2024 Book" in titles
    assert "2024 Mid Year" in titles


@pytest.mark.django_db
def test_filter_by_status(api_client, librarian):
    _created1 = _create_full(api_client, librarian, title="Draft Book")
    _created2 = _create_full(api_client, librarian, title="Published Book")
    api_client.force_authenticate(librarian)
    api_client.post(f"{RESOURCES_URL}{_created2.data['id']}/publish/")

    response = api_client.get(f"{RESOURCES_URL}?status=published")
    assert response.status_code == 200
    assert len(response.data["results"]) == 1
    assert response.data["results"][0]["title"] == "Published Book"

    response = api_client.get(f"{RESOURCES_URL}?status=draft")
    assert response.status_code == 200
    assert len(response.data["results"]) == 1
    assert response.data["results"][0]["title"] == "Draft Book"


@pytest.mark.django_db
def test_filter_by_access_level(api_client, librarian):
    _create_full(
        api_client, librarian, access_level=Resource.AccessLevel.PUBLIC, title="Public Book"
    )
    _create_full(
        api_client, librarian, access_level=Resource.AccessLevel.MEMBER, title="Member Book"
    )
    _create_full(
        api_client, librarian, access_level=Resource.AccessLevel.RESTRICTED, title="Restricted Book"
    )

    response = api_client.get(f"{RESOURCES_URL}?access_level=member")
    assert response.status_code == 200
    assert len(response.data["results"]) == 1
    assert response.data["results"][0]["title"] == "Member Book"


@pytest.mark.django_db
def test_filter_by_category(api_client, librarian):
    _create_full(api_client, librarian, category=Resource.Category.HISTORY, title="History Book")
    _create_full(api_client, librarian, category=Resource.Category.SCIENCE, title="Science Book")

    response = api_client.get(f"{RESOURCES_URL}?category=history")
    assert response.status_code == 200
    assert len(response.data["results"]) == 1
    assert response.data["results"][0]["title"] == "History Book"


@pytest.mark.django_db
def test_filter_by_publisher(api_client, librarian):
    _create_full(api_client, librarian, publisher="Publisher A", title="Book A")
    _create_full(api_client, librarian, publisher="Publisher B", title="Book B")

    response = api_client.get(f"{RESOURCES_URL}?publisher=Publisher A")
    assert response.status_code == 200
    assert len(response.data["results"]) == 1
    assert response.data["results"][0]["title"] == "Book A"


@pytest.mark.django_db
def test_sort_by_title(api_client, librarian):
    _create_full(api_client, librarian, title="Zebra Book")
    _create_full(api_client, librarian, title="Alpha Book")
    _create_full(api_client, librarian, title="Middle Book")

    response = api_client.get(f"{RESOURCES_URL}?ordering=title")
    assert response.status_code == 200
    titles = [r["title"] for r in response.data["results"]]
    assert titles == ["Alpha Book", "Middle Book", "Zebra Book"]

    response = api_client.get(f"{RESOURCES_URL}?ordering=-title")
    assert response.status_code == 200
    titles = [r["title"] for r in response.data["results"]]
    assert titles == ["Zebra Book", "Middle Book", "Alpha Book"]


@pytest.mark.django_db
def test_sort_by_publication_date(api_client, librarian):
    _create_full(api_client, librarian, publication_date="2024", title="2024 Book")
    _create_full(api_client, librarian, publication_date="2022", title="2022 Book")
    _create_full(api_client, librarian, publication_date="2023", title="2023 Book")

    response = api_client.get(f"{RESOURCES_URL}?ordering=publication_date")
    assert response.status_code == 200
    titles = [r["title"] for r in response.data["results"]]
    assert titles == ["2022 Book", "2023 Book", "2024 Book"]


@pytest.mark.django_db
def test_sort_by_created_at(api_client, librarian):
    # Resources are created in sequence, created_at should reflect that
    _r1 = _create_full(api_client, librarian, title="First")
    _r2 = _create_full(api_client, librarian, title="Second")
    _r3 = _create_full(api_client, librarian, title="Third")

    response = api_client.get(f"{RESOURCES_URL}?ordering=created_at")
    assert response.status_code == 200
    titles = [r["title"] for r in response.data["results"]]
    assert titles == ["First", "Second", "Third"]


@pytest.mark.django_db
def test_sort_by_ddc_classification(api_client, librarian):
    _create_full(api_client, librarian, ddc_classification="900", title="History")
    _create_full(api_client, librarian, ddc_classification="500", title="Science")
    _create_full(api_client, librarian, ddc_classification="700", title="Arts")

    response = api_client.get(f"{RESOURCES_URL}?ordering=ddc_classification")
    assert response.status_code == 200
    titles = [r["title"] for r in response.data["results"]]
    assert titles == ["Science", "Arts", "History"]


@pytest.mark.django_db
def test_pagination(api_client, librarian):
    for i in range(25):
        _create_full(api_client, librarian, title=f"Book {i:02d}")

    response = api_client.get(f"{RESOURCES_URL}?page=1&page_size=10")
    assert response.status_code == 200
    assert len(response.data["results"]) == 10

    response = api_client.get(f"{RESOURCES_URL}?page=2&page_size=10")
    assert response.status_code == 200
    assert len(response.data["results"]) == 10

    response = api_client.get(f"{RESOURCES_URL}?page=3&page_size=10")
    assert response.status_code == 200
    assert len(response.data["results"]) == 5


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
