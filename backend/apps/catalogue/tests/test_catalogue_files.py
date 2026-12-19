"""Covers, descriptions and reading e-books online (ILMDAS-55).

A record's files are digital objects (apps.archive); their upload is tested there.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.accounts.constants import ROLE_LIBRARIAN
from apps.accounts.testing import make_user
from apps.archive.models import DigitalObject
from apps.archive.testing import FakeStorage, make_object, use_fake_storage
from apps.audit.models import AuditRecord
from apps.catalogue.models import Resource
from apps.membership import services as membership
from apps.membership.testing import make_plan

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
WEBP = b"RIFF\x10\x00\x00\x00WEBPVP8 " + b"\x00" * 8

_counter = iter(range(1, 100_000))


@pytest.fixture(autouse=True)
def fake_storage(monkeypatch):
    return use_fake_storage(monkeypatch)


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
    make_object(resource, PDF)
    return resource


def _read(client, resource):
    return client.get(f"/api/v1/catalogue/items/{resource.pk}/read/")


# ---- Staff: description and cover ----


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
def test_cover_upload_rejects_malware_before_storage(staff_client):
    from apps.core.scanner import EICAR_SIGNATURE

    book = _resource()
    response = _upload(staff_client, book, "cover", PNG + EICAR_SIGNATURE, "cover.png")
    assert response.status_code == 400
    assert "Malware detected" in str(response.data)
    assert FakeStorage.bodies == {}


@pytest.mark.django_db
def test_only_catalogue_staff_upload_a_cover(api_client):
    book = _resource()
    api_client.force_authenticate(make_user("someone"))
    assert _upload(api_client, book, "cover", PNG).status_code == 403
    api_client.force_authenticate(None)
    assert _upload(api_client, book, "cover", PNG).status_code in (401, 403)


@pytest.mark.django_db
def test_the_old_staff_file_endpoint_is_gone(staff_client):
    # Files are digital objects now, uploaded by archivists in the archive API.
    book = _resource()
    response = staff_client.post(f"/api/v1/catalogue/resources/{book.pk}/file/", {})
    assert response.status_code == 404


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
    assert b"".join(response.streaming_content) == PDF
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
    staff_only = _with_file(_resource(access_level=Resource.AccessLevel.STAFF))
    unfinished = _resource()
    make_object(unfinished, PDF, status=DigitalObject.Status.FAILED)
    master_only = _resource()
    make_object(master_only, PDF, role=DigitalObject.Role.MASTER)
    for resource in (no_file, staff_only, unfinished, master_only):
        assert _read(api_client, resource).status_code == 404
    for resource in (no_file, unfinished, master_only):
        assert api_client.get(f"/api/v1/catalogue/items/{resource.pk}/").data["has_file"] is False


@pytest.mark.django_db
def test_storage_failure_when_reading_is_503(api_client):
    book = _with_file(_resource())
    FakeStorage.fail = True
    assert _read(api_client, book).status_code == 503
