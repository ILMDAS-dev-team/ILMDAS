"""Digital objects: who registers and uploads them, checksums, and public delivery.

ILMDAS-40 (a record has zero or more files), ILMDAS-56 (archivists register objects),
ILMDAS-57 (stored with a checksum, bad files refused), ILMDAS-61 (access is checked
before anything is streamed).
"""

from __future__ import annotations

import hashlib
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone

from apps.accounts.constants import ROLE_DIGITAL_ARCHIVIST, ROLE_LIBRARIAN
from apps.accounts.testing import make_user
from apps.archive.models import DigitalObject
from apps.archive.testing import FakeStorage, make_object, use_fake_storage
from apps.audit.models import AuditRecord
from apps.catalogue.models import Resource
from apps.membership import services as membership
from apps.membership.testing import make_plan

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF"
MP4 = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2" + b"\x00" * 64
M4A = b"\x00\x00\x00\x18ftypM4A \x00\x00\x02\x00isomiso2" + b"\x00" * 64
MP3 = b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x00" * 16
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16

OBJECTS = "/api/v1/archive/objects/"
ITEMS = "/api/v1/catalogue/items/"
RESOURCES = "/api/v1/catalogue/resources/"

_counter = iter(range(1, 100_000))


@pytest.fixture(autouse=True)
def fake_storage(monkeypatch):
    return use_fake_storage(monkeypatch)


@pytest.fixture
def archivist(db):
    return make_user("archivist1", ROLE_DIGITAL_ARCHIVIST)


@pytest.fixture
def archivist_client(api_client, archivist):
    api_client.force_authenticate(archivist)
    return api_client


def _resource(
    *,
    resource_type: str = Resource.ResourceType.VIDEO,
    access_level: str = Resource.AccessLevel.PUBLIC,
    status: str = Resource.ResourceStatus.PUBLISHED,
    category: str = Resource.Category.HISTORY,
) -> Resource:
    return Resource.objects.create(
        identifier=f"RES-DO-{next(_counter):05d}",
        title="A recording",
        resource_type=resource_type,
        access_level=access_level,
        status=status,
        category=category,
        published_at=timezone.now() if status == Resource.ResourceStatus.PUBLISHED else None,
    )


def _register(client, resource, kind="video", **extra):
    return client.post(OBJECTS, {"resource": resource.pk, "kind": kind, **extra}, format="json")


def _upload(client, obj_id, body, name="file.bin", **extra):
    return client.post(
        f"{OBJECTS}{obj_id}/upload/",
        {"file": SimpleUploadedFile(name, body), **extra},
        format="multipart",
    )


# ---- Who may register and upload (ILMDAS-56) ----


@pytest.mark.django_db
def test_an_archivist_registers_and_uploads_a_video(archivist_client):
    video = _resource()
    registered = _register(archivist_client, video, label="Part 1")
    assert registered.status_code == 201
    assert registered.data["status"] == "pending"
    assert registered.data["identifier"].startswith("DO-")
    assert registered.data["resource_identifier"] == video.identifier

    uploaded = _upload(archivist_client, registered.data["id"], MP4, "coffee.mp4")
    assert uploaded.status_code == 200
    data = uploaded.data
    assert data["status"] == "complete"
    assert data["mime"] == "video/mp4"
    assert data["size"] == len(MP4)
    assert data["sha256"] == hashlib.sha256(MP4).hexdigest()
    assert data["fixity_ok"] is True
    assert data["is_deliverable"] is True
    key = DigitalObject.objects.get(pk=data["id"]).object_key
    assert key.startswith(f"archive/{video.identifier}/{data['identifier']}/")
    assert key.endswith(".mp4")
    actions = set(AuditRecord.objects.values_list("action", flat=True))
    assert {"archive.object.registered", "archive.object.uploaded"} <= actions


@pytest.mark.django_db
def test_a_librarian_may_see_files_but_not_register_or_upload(api_client, archivist):
    book = _resource(resource_type=Resource.ResourceType.EBOOK)
    obj = make_object(book, PDF)
    api_client.force_authenticate(make_user("lib1", ROLE_LIBRARIAN))
    assert _register(api_client, book, kind="pdf").status_code == 403
    assert _upload(api_client, obj.pk, PDF).status_code == 403
    assert api_client.delete(f"{OBJECTS}{obj.pk}/").status_code == 403
    # The record screen lists its linked files for library staff (ILMDAS-40).
    listed = api_client.get(OBJECTS, {"resource": book.pk})
    assert listed.status_code == 200
    assert [item["id"] for item in listed.data] == [obj.pk]


@pytest.mark.django_db
def test_members_and_guests_cannot_reach_the_archive_api(api_client):
    api_client.force_authenticate(make_user("member1"))
    assert api_client.get(OBJECTS).status_code == 403
    api_client.force_authenticate(None)
    assert api_client.get(OBJECTS).status_code in (401, 403)


# ---- Files: type, size, checksum, retry (ILMDAS-57, ILMDAS-211, ILMDAS-212) ----


@pytest.mark.django_db
def test_the_file_must_match_the_kind(archivist_client):
    obj = _register(archivist_client, _resource(), kind="video").data
    assert _upload(archivist_client, obj["id"], PDF, "not-a-video.mp4").status_code == 400
    stored = DigitalObject.objects.get(pk=obj["id"])
    # Marked failed with the reason, so the workspace shows why and offers a retry.
    assert (stored.status, stored.failure_reason) == ("failed", "Upload a MP4, WebM or Ogg file.")
    assert FakeStorage.bodies == {}


@pytest.mark.django_db
def test_audio_accepts_mp3_and_m4a_and_serves_them_as_audio(archivist_client):
    song = _resource(resource_type=Resource.ResourceType.AUDIO)
    mp3 = _register(archivist_client, song, kind="audio").data
    assert _upload(archivist_client, mp3["id"], MP3, "song.mp3").data["mime"] == "audio/mpeg"
    m4a = _register(archivist_client, song, kind="audio").data
    assert _upload(archivist_client, m4a["id"], M4A, "song.m4a").data["mime"] == "audio/mp4"
    # An MP4 container uploaded as audio is served as audio.
    other = _register(archivist_client, song, kind="audio").data
    assert _upload(archivist_client, other["id"], MP4, "song.mp4").data["mime"] == "audio/mp4"


@pytest.mark.django_db
def test_files_over_the_kind_limit_are_refused(archivist_client):
    obj = _register(archivist_client, _resource(), kind="video").data
    with override_settings(ARCHIVE_MAX_BYTES_VIDEO=10):
        response = _upload(archivist_client, obj["id"], MP4)
    assert response.status_code == 400
    assert FakeStorage.bodies == {}


@pytest.mark.django_db
def test_a_checksum_mismatch_is_kept_as_failed_and_can_be_retried(archivist_client):
    obj = _register(archivist_client, _resource(), kind="video").data
    response = _upload(archivist_client, obj["id"], MP4, sha256="0" * 64)
    assert response.status_code == 400
    stored = DigitalObject.objects.get(pk=obj["id"])
    assert stored.status == "failed"
    assert "Checksum" in stored.failure_reason
    assert FakeStorage.bodies == {}  # the bad copy is not kept

    retry = _upload(archivist_client, obj["id"], MP4, sha256=hashlib.sha256(MP4).hexdigest())
    assert retry.status_code == 200
    assert retry.data["status"] == "complete"
    assert retry.data["failure_reason"] == ""


@pytest.mark.django_db
def test_clamav_clean_upload_records_clean_and_allows_publishing(archivist_client, api_client):
    book = _resource(
        resource_type=Resource.ResourceType.EBOOK, status=Resource.ResourceStatus.DRAFT
    )
    obj = _register(archivist_client, book, kind="pdf").data
    clean = {"status": "clean", "detail": "ClamAV scan clean"}
    with patch("apps.archive.services.scan_object", return_value=clean):
        uploaded = _upload(archivist_client, obj["id"], PDF, "book.pdf")
    assert uploaded.status_code == 200, uploaded.data
    assert uploaded.data["scan_status"] == "clean"
    assert uploaded.data["scan_label"] == "Scan clean"
    assert uploaded.data["scan_detail"] == "ClamAV scan clean"

    # Scan fields are server-owned and cannot be forged by a client.
    forged = archivist_client.patch(
        f"{OBJECTS}{obj['id']}/",
        {"scan_status": "infected", "scan_detail": "forged"},
        format="json",
    )
    assert forged.status_code == 200
    assert forged.data["scan_status"] == "clean"
    assert forged.data["scan_detail"] == "ClamAV scan clean"

    api_client.force_authenticate(make_user("lib_publish", ROLE_LIBRARIAN))
    published = api_client.post(f"{RESOURCES}{book.pk}/publish/")
    assert published.status_code == 200, published.data
    assert published.data["status"] == Resource.ResourceStatus.PUBLISHED


@pytest.mark.django_db
def test_infected_upload_is_refused_without_reaching_storage(archivist_client):
    obj = _register(archivist_client, _resource(), kind="video").data
    infected = {"status": "infected", "detail": "ClamAV detected Test-Signature"}
    with patch("apps.archive.services.scan_object", return_value=infected):
        response = _upload(archivist_client, obj["id"], MP4, "clip.mp4")
    assert response.status_code == 400
    assert response.data["code"] == "validation_error"
    assert "Test-Signature" in str(response.data)
    assert FakeStorage.bodies == {}
    stored = DigitalObject.objects.get(pk=obj["id"])
    assert stored.status == DigitalObject.Status.FAILED
    assert stored.failure_reason == "Malware detected: ClamAV detected Test-Signature"


@pytest.mark.django_db
def test_replacing_a_clean_file_with_a_pending_scan_blocks_publishing(archivist_client, api_client):
    book = _resource(
        resource_type=Resource.ResourceType.EBOOK, status=Resource.ResourceStatus.DRAFT
    )
    obj = _register(archivist_client, book, kind="pdf").data
    with patch(
        "apps.archive.services.scan_object",
        return_value={"status": "clean", "detail": "ClamAV scan clean"},
    ):
        assert _upload(archivist_client, obj["id"], PDF, "book.pdf").status_code == 200

    pending = {"status": "pending", "detail": "Not yet scanned: antivirus engine unavailable."}
    with patch("apps.archive.services.scan_object", return_value=pending):
        replaced = _upload(archivist_client, obj["id"], PDF + b"%changed", "book.pdf")
    assert replaced.status_code == 200
    assert replaced.data["scan_status"] == "pending"

    api_client.force_authenticate(make_user("lib_pending", ROLE_LIBRARIAN))
    refused = api_client.post(f"{RESOURCES}{book.pk}/publish/")
    assert refused.status_code == 400
    assert refused.data["code"] == "scan_not_clean"


@pytest.mark.django_db
def test_rescan_endpoint_reports_clean_and_infected_results(archivist_client, api_client):
    obj = _register(archivist_client, _resource(), kind="video").data
    assert _upload(archivist_client, obj["id"], MP4, "clip.mp4").status_code == 200

    with patch(
        "apps.archive.services.scan_object",
        return_value={"status": "clean", "detail": "ClamAV scan clean"},
    ):
        clean = archivist_client.post(f"{OBJECTS}{obj['id']}/rescan/")
    assert clean.status_code == 200, clean.data
    assert clean.data["scan_status"] == "clean"
    assert clean.data["scan_label"] == "Scan clean"

    with patch(
        "apps.archive.services.scan_object",
        return_value={"status": "infected", "detail": "ClamAV detected Test-Signature"},
    ):
        infected = archivist_client.post(f"{OBJECTS}{obj['id']}/rescan/")
    assert infected.status_code == 200, infected.data
    assert infected.data["scan_status"] == "infected"
    assert infected.data["scan_label"] == "Malware detected"

    api_client.force_authenticate(make_user("lib_rescan", ROLE_LIBRARIAN))
    assert api_client.post(f"{OBJECTS}{obj['id']}/rescan/").status_code == 403


@pytest.mark.django_db
def test_storage_down_marks_the_upload_failed_with_a_reason(archivist_client):
    obj = _register(archivist_client, _resource(), kind="video").data
    FakeStorage.fail = True
    assert _upload(archivist_client, obj["id"], MP4).status_code == 503
    stored = DigitalObject.objects.get(pk=obj["id"])
    assert stored.status == "failed"
    assert stored.failure_reason
    assert AuditRecord.objects.filter(action="archive.object.upload_failed").exists()


@pytest.mark.django_db
def test_replacing_a_file_deletes_the_old_copy(archivist_client):
    obj = _register(archivist_client, _resource(), kind="video").data
    _upload(archivist_client, obj["id"], MP4)
    first_key = DigitalObject.objects.get(pk=obj["id"]).object_key
    _upload(archivist_client, obj["id"], MP4 + b"\x00")
    assert FakeStorage.deleted == [first_key]


@pytest.mark.django_db
def test_the_record_and_kind_are_fixed_but_rights_can_be_edited(archivist_client):
    obj = _register(archivist_client, _resource(), kind="video").data
    url = f"{OBJECTS}{obj['id']}/"
    assert archivist_client.patch(url, {"kind": "audio"}, format="json").status_code == 400
    edited = archivist_client.patch(
        url,
        {"rights_statement": "CC BY-SA 4.0", "attribution": "Wikimedia Commons"},
        format="json",
    )
    assert edited.status_code == 200
    assert edited.data["rights_statement"] == "CC BY-SA 4.0"


@pytest.mark.django_db
def test_deleting_an_object_removes_its_file(archivist_client):
    video = _resource()
    obj = make_object(video, MP4, kind="video", mime="video/mp4")
    assert archivist_client.delete(f"{OBJECTS}{obj.pk}/").status_code == 204
    assert FakeStorage.deleted == [obj.object_key]
    assert not DigitalObject.objects.filter(pk=obj.pk).exists()


@pytest.mark.django_db
def test_staff_preview_streams_masters_and_drafts(archivist_client):
    draft = _resource(status=Resource.ResourceStatus.DRAFT)
    master = make_object(draft, PNG, kind="image", mime="image/png", role="master")
    response = archivist_client.get(f"{OBJECTS}{master.pk}/content/")
    assert response.status_code == 200
    assert b"".join(response.streaming_content) == PNG


# ---- Public delivery (ILMDAS-61, SRS FR-ARC-006) ----


def _media(client, resource, obj, **headers):
    return client.get(f"{ITEMS}{resource.pk}/media/{obj.pk}/", **headers)


@pytest.mark.django_db
def test_the_detail_lists_only_complete_access_copies(api_client):
    video = _resource()
    good = make_object(video, MP4, kind="video", mime="video/mp4")
    make_object(video, MP4, kind="video", mime="video/mp4", status="failed")
    make_object(video, MP4, kind="video", mime="video/mp4", status="pending")
    make_object(video, MP4, kind="video", mime="video/mp4", role="master")
    detail = api_client.get(f"{ITEMS}{video.pk}/").data
    assert detail["has_file"] is True
    assert [m["id"] for m in detail["media"]] == [good.pk]
    assert set(detail["media"][0]) == {
        "id",
        "kind",
        "label",
        "mime",
        "size",
        "duration_seconds",
        "pages",
        "reflowable",
        "rights_statement",
        "attribution",
        "source_url",
        "can_open",
        "watermark_required",
        "transcript",
    }
    # No storage details reach the public.
    assert "object_key" not in str(detail)


@pytest.mark.django_db
def test_players_get_byte_ranges(api_client):
    video = _resource()
    obj = make_object(video, MP4, kind="video", mime="video/mp4")

    whole = _media(api_client, video, obj)
    assert whole.status_code == 200
    assert whole["Accept-Ranges"] == "bytes"
    assert whole["Content-Length"] == str(len(MP4))
    assert b"".join(whole.streaming_content) == MP4

    part = _media(api_client, video, obj, HTTP_RANGE="bytes=4-11")
    assert part.status_code == 206
    assert part["Content-Range"] == f"bytes 4-11/{len(MP4)}"
    assert b"".join(part.streaming_content) == MP4[4:12]

    tail = _media(api_client, video, obj, HTTP_RANGE="bytes=-10")
    assert b"".join(tail.streaming_content) == MP4[-10:]

    beyond = _media(api_client, video, obj, HTTP_RANGE=f"bytes={len(MP4)}-")
    assert beyond.status_code == 416
    assert beyond["Content-Range"] == f"bytes */{len(MP4)}"

    for response in (whole, part):
        assert response["Content-Type"] == "video/mp4"
        assert response["X-Content-Type-Options"] == "nosniff"
        assert response["Cache-Control"] == "private, no-store"
    # One open is audited, not one per range.
    assert AuditRecord.objects.filter(action="catalogue.item.opened").count() == 1


@pytest.mark.django_db
def test_media_follows_the_access_rules(api_client):
    librarian = make_user("lib2", ROLE_LIBRARIAN)
    plan = make_plan(
        name="History listener",
        slug="history-listener",
        price=Decimal("100.00"),
        duration_months=12,
        covered_subjects=[Resource.Category.HISTORY],
    )
    lecture = _resource(access_level=Resource.AccessLevel.MEMBER)
    obj = make_object(lecture, MP4, kind="video", mime="video/mp4")

    assert _media(api_client, lecture, obj).status_code == 401
    reader = make_user("reader2")
    api_client.force_authenticate(reader)
    assert _media(api_client, lecture, obj).status_code == 403
    assert api_client.get(f"{ITEMS}{lecture.pk}/").data["media"][0]["can_open"] is False

    request = membership.create_request(reader, plan)
    membership.record_payment(request, actor=librarian, method="cash", reference="R-2")
    membership.approve(request, actor=librarian)
    assert _media(api_client, lecture, obj).status_code == 200
    assert api_client.get(f"{ITEMS}{lecture.pk}/").data["media"][0]["can_open"] is True


@pytest.mark.django_db
def test_an_object_can_be_stricter_than_its_record_and_denials_are_audited(api_client):
    manuscript = _resource(resource_type=Resource.ResourceType.MANUSCRIPT)
    scan = make_object(manuscript, PNG, kind="image", mime="image/png", access_level="restricted")
    assert api_client.get(f"{ITEMS}{manuscript.pk}/").data["media"][0]["can_open"] is False
    api_client.force_authenticate(make_user("reader3"))
    assert _media(api_client, manuscript, scan).status_code == 403
    denied = AuditRecord.objects.filter(action="catalogue.item.denied")
    assert denied.count() == 1
    assert denied.get().outcome == "denied"


@pytest.mark.django_db
def test_masters_and_other_records_files_are_never_served_publicly(api_client):
    video = _resource()
    master = make_object(video, MP4, kind="video", mime="video/mp4", role="master")
    other = make_object(_resource(), MP4, kind="video", mime="video/mp4")
    assert _media(api_client, video, master).status_code == 404
    assert _media(api_client, video, other).status_code == 404
    draft = _resource(status=Resource.ResourceStatus.DRAFT)
    draft_obj = make_object(draft, MP4, kind="video", mime="video/mp4")
    assert _media(api_client, draft, draft_obj).status_code == 404


@pytest.mark.django_db
def test_storage_failure_while_playing_is_503(api_client):
    video = _resource()
    obj = make_object(video, MP4, kind="video", mime="video/mp4")
    FakeStorage.fail = True
    assert _media(api_client, video, obj).status_code == 503


# ---- Review fixes (PR #45) ----


@pytest.mark.django_db
def test_a_failed_replacement_keeps_the_published_file(archivist_client, api_client):
    video = _resource()
    obj = make_object(video, MP4, kind="video", mime="video/mp4")
    published_key = obj.object_key

    FakeStorage.fail = True
    assert _upload(archivist_client, obj.pk, MP4 + b"\x01").status_code == 503
    FakeStorage.fail = False
    assert _upload(archivist_client, obj.pk, MP4, sha256="0" * 64).status_code == 400

    obj.refresh_from_db()
    assert (obj.status, obj.object_key) == ("complete", published_key)
    assert AuditRecord.objects.filter(action="archive.object.upload_failed").count() == 2
    # Readers still get the file.
    assert _media(api_client, video, obj).status_code == 200


@pytest.mark.django_db
def test_an_empty_file_is_refused(archivist_client):
    obj = _register(archivist_client, _resource(), kind="video").data
    assert _upload(archivist_client, obj["id"], b"").status_code == 400
    stored = DigitalObject.objects.get(pk=obj["id"])
    assert (stored.status, stored.failure_reason) == ("failed", "The file is empty.")


@pytest.mark.django_db
def test_an_object_level_can_tighten_but_never_loosen_its_record(api_client):
    restricted = _resource(access_level=Resource.AccessLevel.RESTRICTED)
    loose = make_object(restricted, MP4, kind="video", mime="video/mp4", access_level="public")
    assert api_client.get(f"{ITEMS}{restricted.pk}/").data["media"][0]["can_open"] is False
    assert _media(api_client, restricted, loose).status_code == 401
    api_client.force_authenticate(make_user("reader-loose"))
    assert _media(api_client, restricted, loose).status_code == 403


@pytest.mark.django_db
def test_read_opens_the_pdf_the_detail_offers(api_client):
    book = _resource(resource_type=Resource.ResourceType.EBOOK)
    make_object(book, PDF, access_level="restricted")  # first by sequence, but closed
    open_pdf = make_object(book, PDF + b"%open")
    media = api_client.get(f"{ITEMS}{book.pk}/").data["media"]
    assert [m["can_open"] for m in media] == [False, True]
    response = api_client.get(f"{ITEMS}{book.pk}/read/")
    assert response.status_code == 200
    assert b"".join(response.streaming_content) == PDF + b"%open"
    assert open_pdf.pk == media[1]["id"]


@pytest.mark.django_db
def test_head_sends_headers_without_reading_storage_or_auditing(api_client):
    video = _resource()
    obj = make_object(video, MP4, kind="video", mime="video/mp4")
    FakeStorage.fail = True  # a HEAD must not touch storage at all
    response = api_client.head(f"{ITEMS}{video.pk}/media/{obj.pk}/", HTTP_RANGE="bytes=0-9")
    assert response.status_code == 206
    assert response["Content-Range"] == f"bytes 0-9/{len(MP4)}"
    assert response["Content-Type"] == "video/mp4"
    assert not AuditRecord.objects.filter(action="catalogue.item.opened").exists()


@pytest.mark.django_db
def test_the_staff_record_list_does_not_query_files_per_record(api_client):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    api_client.force_authenticate(make_user("lib-list", ROLE_LIBRARIAN))

    def count_queries() -> int:
        with CaptureQueriesContext(connection) as queries:
            response = api_client.get("/api/v1/catalogue/resources/")
        assert response.status_code == 200
        return len(queries)

    make_object(_resource(), MP4, kind="video", mime="video/mp4")
    one = count_queries()
    for _ in range(4):
        make_object(_resource(), MP4, kind="video", mime="video/mp4")
    assert count_queries() == one
    listed = api_client.get("/api/v1/catalogue/resources/").data
    rows = listed["results"] if isinstance(listed, dict) else listed
    assert all(row["has_file"] for row in rows)
