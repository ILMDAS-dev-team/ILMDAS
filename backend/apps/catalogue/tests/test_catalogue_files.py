"""Covers, descriptions and reading e-books online (ILMDAS-55)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone

from apps.accounts.constants import ROLE_LIBRARIAN
from apps.accounts.testing import make_user
from apps.audit.models import AuditRecord
from apps.catalogue import services
from apps.catalogue.models import Resource
from apps.core.storage import ObjectStorageError, StoredObject
from apps.membership import services as membership
from apps.membership.testing import make_plan

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
WEBP = b"RIFF\x10\x00\x00\x00WEBPVP8 " + b"\x00" * 8

_counter = iter(range(1, 100_000))


class FakeStorage:
    """Stands in for ObjectStorage so tests don't need S3."""

    bodies: dict[str, bytes] = {}
    deleted: list[str] = []
    fail = False

    def put_private(self, object_key, body, content_type="application/octet-stream"):
        if FakeStorage.fail:
            raise ObjectStorageError("storage is down")
        FakeStorage.bodies[object_key] = body
        return StoredObject(
            reference=f"s3://test/{object_key}", checksum_sha256="0" * 64, object_key=object_key
        )

    def get_private(self, object_key):
        if FakeStorage.fail:
            raise ObjectStorageError("storage is down")
        return FakeStorage.bodies[object_key]

    def delete(self, object_key):
        if object_key:
            FakeStorage.deleted.append(object_key)
            FakeStorage.bodies.pop(object_key, None)


@pytest.fixture(autouse=True)
def fake_storage(monkeypatch):
    FakeStorage.bodies = {}
    FakeStorage.deleted = []
    FakeStorage.fail = False
    monkeypatch.setattr(services, "ObjectStorage", FakeStorage)
    return FakeStorage


@pytest.fixture
def librarian(db):
    return make_user("lib1", ROLE_LIBRARIAN)


@pytest.fixture
def staff_client(api_client, librarian):
    api_client.force_authenticate(librarian)
    return api_client


def _resource(
    *,
    resource_type: str = Resource.ResourceType.EBOOK,
    access_level: str = Resource.AccessLevel.PUBLIC,
    status: str = Resource.ResourceStatus.PUBLISHED,
    category: str = Resource.Category.HISTORY,
) -> Resource:
    return Resource.objects.create(
        identifier=f"RES-FILE-{next(_counter):05d}",
        title="A book",
        resource_type=resource_type,
        access_level=access_level,
        status=status,
        category=category,
        published_at=timezone.now() if status == Resource.ResourceStatus.PUBLISHED else None,
    )


def _upload(client, resource, kind, body, name="book.pdf"):
    return client.post(
        f"/api/v1/catalogue/resources/{resource.pk}/{kind}/",
        {"file": SimpleUploadedFile(name, body)},
        format="multipart",
    )


def _with_file(resource: Resource) -> Resource:
    key = f"catalogue/files/{resource.identifier}/x.pdf"
    FakeStorage.bodies[key] = PDF
    resource.file_object_key = key
    resource.file_name = "The Book.pdf"
    resource.file_mime = "application/pdf"
    resource.file_size = len(PDF)
    resource.save()
    return resource


def _read(client, resource):
    return client.get(f"/api/v1/catalogue/items/{resource.pk}/read/")


# ---- Staff: description, cover and file ----


@pytest.mark.django_db
def test_staff_edit_the_description_and_the_public_page_shows_it(staff_client, api_client):
    book = _resource()
    response = staff_client.patch(
        f"/api/v1/catalogue/resources/{book.pk}/", {"description": "A history."}, format="json"
    )
    assert response.status_code == 200
    assert response.data["description"] == "A history."
    api_client.force_authenticate(None)
    assert api_client.get(f"/api/v1/catalogue/items/{book.pk}/").data["description"] == "A history."


@pytest.mark.django_db
def test_description_is_at_most_2000_characters(staff_client):
    book = _resource()
    response = staff_client.patch(
        f"/api/v1/catalogue/resources/{book.pk}/", {"description": "x" * 2001}, format="json"
    )
    assert response.status_code == 400


@pytest.mark.django_db
def test_staff_upload_and_replace_a_cover(staff_client):
    book = _resource()
    first = _upload(staff_client, book, "cover", PNG, "cover.png")
    assert first.status_code == 200
    assert first.data["has_cover"] is True
    book.refresh_from_db()
    old_key = book.cover_object_key
    assert old_key.startswith(f"catalogue/covers/{book.identifier}/")

    assert _upload(staff_client, book, "cover", WEBP, "cover.webp").status_code == 200
    book.refresh_from_db()
    assert book.cover_mime == "image/webp"
    assert FakeStorage.deleted == [old_key]
    assert AuditRecord.objects.filter(action="catalogue.resource.cover_uploaded").count() == 2

    preview = staff_client.get(f"/api/v1/catalogue/resources/{book.pk}/cover/")
    assert preview.status_code == 200
    assert preview["Content-Type"] == "image/webp"


@pytest.mark.django_db
def test_cover_must_be_an_image_of_at_most_2_mb(staff_client):
    book = _resource()
    assert _upload(staff_client, book, "cover", PDF, "cover.png").status_code == 400
    big = PNG + b"\x00" * (2 * 1024 * 1024)
    assert _upload(staff_client, book, "cover", big, "cover.png").status_code == 400
    assert FakeStorage.bodies == {}


@pytest.mark.django_db
def test_staff_upload_a_pdf_replace_it_and_remove_it(staff_client):
    book = _resource()
    response = _upload(staff_client, book, "file", PDF, "Seenaa.pdf")
    assert response.status_code == 200
    assert response.data["has_file"] is True
    assert response.data["file_name"] == "Seenaa.pdf"
    assert response.data["file_size"] == len(PDF)
    book.refresh_from_db()
    first_key = book.file_object_key
    assert first_key.startswith(f"catalogue/files/{book.identifier}/")
    assert first_key.endswith(".pdf")

    _upload(staff_client, book, "file", PDF, "Second.pdf")
    assert FakeStorage.deleted == [first_key]

    removed = staff_client.delete(f"/api/v1/catalogue/resources/{book.pk}/file/")
    assert removed.data["has_file"] is False
    actions = set(AuditRecord.objects.values_list("action", flat=True))
    assert {"catalogue.resource.file_uploaded", "catalogue.resource.file_removed"} <= actions


@pytest.mark.django_db
def test_file_must_be_a_pdf_within_the_size_limit(staff_client):
    book = _resource()
    assert _upload(staff_client, book, "file", PNG, "book.pdf").status_code == 400
    with override_settings(CATALOGUE_MAX_FILE_BYTES=10):
        assert _upload(staff_client, book, "file", PDF).status_code == 400


@pytest.mark.django_db
def test_only_e_books_take_a_file(staff_client):
    printed = _resource(resource_type=Resource.ResourceType.BOOK)
    assert _upload(staff_client, printed, "file", PDF).status_code == 409


@pytest.mark.django_db
def test_storage_failure_answers_503_and_changes_nothing(staff_client):
    book = _resource()
    FakeStorage.fail = True
    assert _upload(staff_client, book, "file", PDF).status_code == 503
    book.refresh_from_db()
    assert book.has_file is False


@pytest.mark.django_db
def test_only_catalogue_staff_upload(api_client):
    book = _resource()
    api_client.force_authenticate(make_user("someone"))
    assert _upload(api_client, book, "file", PDF).status_code == 403
    api_client.force_authenticate(None)
    assert _upload(api_client, book, "cover", PNG).status_code in (401, 403)


# ---- Public: covers ----


@pytest.mark.django_db
def test_anyone_sees_the_cover_of_a_listed_record(api_client):
    book = _resource(access_level=Resource.AccessLevel.MEMBER)
    FakeStorage.bodies["k.png"] = PNG
    book.cover_object_key, book.cover_mime = "k.png", "image/png"
    book.save()

    item = api_client.get(f"/api/v1/catalogue/items/{book.pk}/").data
    assert item["has_cover"] is True
    response = api_client.get(f"/api/v1/catalogue/items/{book.pk}/cover/")
    assert response.status_code == 200
    assert response.content == PNG
    assert response["X-Content-Type-Options"] == "nosniff"
    assert "max-age" in response["Cache-Control"]

    draft = _resource(status=Resource.ResourceStatus.DRAFT)
    draft.cover_object_key = "k.png"
    draft.save()
    assert api_client.get(f"/api/v1/catalogue/items/{draft.pk}/cover/").status_code == 404
    assert api_client.get(f"/api/v1/catalogue/items/{_resource().pk}/cover/").status_code == 404


# ---- Public: reading ----


@pytest.mark.django_db
def test_anyone_reads_an_open_access_e_book_inline(api_client):
    book = _with_file(_resource())
    assert api_client.get(f"/api/v1/catalogue/items/{book.pk}/").data["has_file"] is True

    response = _read(api_client, book)
    assert response.status_code == 200
    assert response.content == PDF
    assert response["Content-Type"] == "application/pdf"
    assert response["Content-Disposition"].startswith("inline")
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["Cache-Control"] == "private, no-store"
    assert "frame-ancestors 'self' http://localhost:3010" in response["Content-Security-Policy"]
    assert "X-Frame-Options" not in response
    assert AuditRecord.objects.filter(action="catalogue.item.opened").count() == 1


@pytest.mark.django_db
def test_members_only_book_follows_the_plan(api_client, librarian):
    plan = make_plan(
        name="History reader",
        slug="history-reader",
        price=Decimal("250.00"),
        duration_months=12,
        covered_subjects=[Resource.Category.HISTORY],
    )
    history = _with_file(_resource(access_level=Resource.AccessLevel.MEMBER))
    science = _with_file(
        _resource(access_level=Resource.AccessLevel.MEMBER, category=Resource.Category.SCIENCE)
    )

    guest = _read(api_client, history)
    assert guest.status_code in (401, 403)
    assert guest.data["code"] == "authentication_error"

    reader = make_user("reader1")
    api_client.force_authenticate(reader)
    assert _read(api_client, history).status_code == 403

    request = membership.create_request(reader, plan)
    membership.record_payment(request, actor=librarian, method="cash", reference="R-1")
    membership.approve(request, actor=librarian)
    assert _read(api_client, history).status_code == 200
    assert _read(api_client, science).status_code == 403
    assert AuditRecord.objects.filter(action="catalogue.item.opened").count() == 1


@pytest.mark.django_db
def test_nothing_to_read_is_404(api_client):
    no_file = _resource()
    video = _with_file(_resource(resource_type=Resource.ResourceType.VIDEO))
    staff_only = _with_file(_resource(access_level=Resource.AccessLevel.STAFF))
    for resource in (no_file, video, staff_only):
        assert _read(api_client, resource).status_code == 404
    assert api_client.get(f"/api/v1/catalogue/items/{video.pk}/").data["has_file"] is False


@pytest.mark.django_db
def test_storage_failure_when_reading_is_503(api_client):
    book = _with_file(_resource())
    FakeStorage.fail = True
    assert _read(api_client, book).status_code == 503
