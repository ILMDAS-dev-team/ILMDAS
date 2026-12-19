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
        # First-version e-book metadata required at registration.
        "publisher": "IQQO Press",
        "publication_year": 2024,
        "acquisition_model": Resource.AcquisitionModel.PURCHASED,
        "access_scope": Resource.AccessScope.PUBLIC,
        "vendor_url": "https://example.org/ebook.epub",
        "file_format": Resource.FileFormat.EPUB,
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
        resource_type=Resource.ResourceType.BOOK,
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
            "publication_date": "2024",
            "language": Resource.Language.AMHARIC,
            "access_level": Resource.AccessLevel.MEMBER,
        },
        format="json",
    )
    assert response.status_code == 200
    assert response.data["identifier"] == created["identifier"]
    assert response.data["title"] == "Rural water systems in Ethiopia (2nd edition)"
    assert response.data["resource_type"] == "journal"
    assert response.data["publication_date"] == "2024"
    assert response.data["language_label"] == "Amharic"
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
def test_review_archive_and_restore_status_workflow(api_client, librarian):
    created = _create(api_client, librarian).data
    resource_id = created["id"]
    api_client.force_authenticate(librarian)

    submitted = api_client.post(f"{RESOURCES_URL}{resource_id}/submit-review/")
    assert submitted.status_code == 200, submitted.data
    assert submitted.data["status"] == Resource.ResourceStatus.PENDING_REVIEW
    assert submitted.data["status_label"] == "Pending review"
    assert Resource.objects.get(pk=resource_id).status == Resource.ResourceStatus.PENDING_REVIEW

    # Pending-review records stay out of the public catalogue.
    public = api_client.get("/api/v1/catalogue/items/")
    assert resource_id not in [row["id"] for row in public.data["results"]]

    published = api_client.post(f"{RESOURCES_URL}{resource_id}/publish/")
    assert published.status_code == 200, published.data
    assert published.data["status"] == Resource.ResourceStatus.PUBLISHED

    archived = api_client.post(f"{RESOURCES_URL}{resource_id}/archive/")
    assert archived.status_code == 200, archived.data
    assert archived.data["status"] == Resource.ResourceStatus.ARCHIVED
    public = api_client.get("/api/v1/catalogue/items/")
    assert resource_id not in [row["id"] for row in public.data["results"]]

    refused_publish = api_client.post(f"{RESOURCES_URL}{resource_id}/publish/")
    assert refused_publish.status_code == 400
    assert "status" in refused_publish.data["errors"]
    refused_review = api_client.post(f"{RESOURCES_URL}{resource_id}/submit-review/")
    assert refused_review.status_code == 400

    restored = api_client.post(f"{RESOURCES_URL}{resource_id}/restore/")
    assert restored.status_code == 200, restored.data
    assert restored.data["status"] == Resource.ResourceStatus.DRAFT

    actions = _actions()
    assert "catalogue.resource.submitted_for_review" in actions
    assert "catalogue.resource.archived" in actions
    assert "catalogue.resource.restored" in actions


@pytest.mark.django_db
def test_pending_review_and_archived_records_are_not_public(api_client):
    pending = Resource.objects.create(
        identifier="RES-PENDING-1",
        title="Pending title",
        resource_type=Resource.ResourceType.BOOK,
        status=Resource.ResourceStatus.PENDING_REVIEW,
    )
    archived = Resource.objects.create(
        identifier="RES-ARCHIVED-1",
        title="Archived title",
        resource_type=Resource.ResourceType.BOOK,
        status=Resource.ResourceStatus.ARCHIVED,
    )
    assert pending.status != archived.status
    listing = api_client.get("/api/v1/catalogue/items/")
    assert listing.data["results"] == []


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
    assert {"value": "licensed_digital", "label": "Licensed digital"} in body["ownerships"]
    assert {"value": "history", "label": "History"} in body["categories"]
    assert {"value": "draft", "label": "Draft"} in body["statuses"]
    assert {"value": "pending_review", "label": "Pending review"} in body["statuses"]
    assert {"value": "published", "label": "Published"} in body["statuses"]
    assert {"value": "archived", "label": "Archived"} in body["statuses"]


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


@pytest.mark.django_db
def test_publishing_requires_a_clean_scan_for_stored_files(api_client, librarian):
    from apps.archive import services as archive_services
    from apps.archive.models import DigitalObject
    from apps.archive.testing import FakeStorage, use_fake_storage

    created = _create(api_client, librarian, title="Scanned item").data
    resource = Resource.objects.get(pk=created["id"])
    obj = archive_services.register_object(
        resource,
        {"kind": DigitalObject.Kind.PDF, "role": DigitalObject.Role.ACCESS},
        actor=librarian,
    )
    from django.core.files.uploadedfile import SimpleUploadedFile

    with pytest.MonkeyPatch.context() as monkeypatch:
        use_fake_storage(monkeypatch)
        uploaded = archive_services.upload_file(
            obj,
            SimpleUploadedFile("sample.pdf", b"%PDF-1.4\n%%EOF\n", content_type="application/pdf"),
            actor=librarian,
        )
    assert uploaded.scan_status == DigitalObject.ScanStatus.PENDING
    assert uploaded.get_scan_status_display() == "Not yet scanned"

    api_client.force_authenticate(librarian)
    refused = api_client.post(f"{RESOURCES_URL}{created['id']}/publish/")
    assert refused.status_code == 400
    assert refused.data["code"] == "scan_not_clean"
    assert Resource.objects.get(pk=created["id"]).status == Resource.ResourceStatus.DRAFT
    assert "catalogue.resource.published" not in _actions()

    for unclean in (DigitalObject.ScanStatus.INFECTED, DigitalObject.ScanStatus.SKIPPED):
        archive_services.apply_scan_result(uploaded, status=unclean, actor=librarian)
        still_refused = api_client.post(f"{RESOURCES_URL}{created['id']}/publish/")
        assert still_refused.status_code == 400
        assert still_refused.data["code"] == "scan_not_clean"

    archive_services.apply_scan_result(
        uploaded,
        status=DigitalObject.ScanStatus.CLEAN,
        detail="ClamAV scan clean",
        actor=librarian,
    )
    allowed = api_client.post(f"{RESOURCES_URL}{created['id']}/publish/")
    assert allowed.status_code == 200
    assert allowed.data["status"] == "published"
    assert FakeStorage.bodies  # storage was used for the upload
