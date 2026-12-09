"""The Archive workspace: transcript review, integrity checks and the object list.

ILMDAS-60 and ILMDAS-242 (text is approved before it is searchable), ILMDAS-53 and
ILMDAS-180 (approved text is found by search, but never shown to a reader who can't
open the object), FR-ARC-002 (fixity), ILMDAS-62 (watermark flag).
"""

from __future__ import annotations

from decimal import Decimal
from io import StringIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.utils import timezone

from apps.accounts.constants import ROLE_DIGITAL_ARCHIVIST, ROLE_LIBRARIAN
from apps.accounts.testing import make_user
from apps.archive.models import DigitalObject
from apps.archive.testing import FakeStorage, make_object, use_fake_storage
from apps.audit.models import AuditOutcome, AuditRecord
from apps.catalogue import indexing
from apps.catalogue.models import Resource
from apps.membership import services as membership
from apps.membership.testing import make_plan

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
OBJECTS = "/api/v1/archive/objects/"
ITEMS = "/api/v1/catalogue/items/"
WORD = "Abbaa Gadaa"

_counter = iter(range(1, 100_000))


class RecordingIndex:
    def __init__(self):
        self.documents: dict[str, dict] = {}

    def index_document(self, document_id, document, *, refresh=True):
        self.documents[str(document_id)] = dict(document)

    def delete_document(self, document_id, *, refresh=True):
        self.documents.pop(str(document_id), None)


@pytest.fixture(autouse=True)
def fake_storage(monkeypatch):
    return use_fake_storage(monkeypatch)


@pytest.fixture(autouse=True)
def search_index(monkeypatch):
    index = RecordingIndex()
    monkeypatch.setattr(indexing, "CatalogueIndex", lambda: index)
    return index


@pytest.fixture
def archivist(db):
    return make_user("review_archivist", ROLE_DIGITAL_ARCHIVIST)


@pytest.fixture
def archivist_client(api_client, archivist):
    api_client.force_authenticate(archivist)
    return api_client


def _manuscript(
    *,
    access_level: str = Resource.AccessLevel.PUBLIC,
    title: str = "Letter from Finfinne",
) -> Resource:
    return Resource.objects.create(
        identifier=f"RES-AR-{next(_counter):05d}",
        title=title,
        resource_type=Resource.ResourceType.MANUSCRIPT,
        access_level=access_level,
        status=Resource.ResourceStatus.PUBLISHED,
        category=Resource.Category.HISTORY,
        published_at=timezone.now(),
    )


def _scan(resource: Resource, **extra) -> DigitalObject:
    return make_object(resource, PNG, kind="image", mime="image/png", **extra)


def _save(client, obj, text):
    return client.post(f"{OBJECTS}{obj.pk}/transcript/", {"transcript": text}, format="json")


def _search(client, text):
    return [item["id"] for item in client.get(ITEMS, {"q": text}).data["results"]]


@pytest.mark.django_db
def test_text_is_searchable_only_after_it_is_approved(archivist_client, api_client, archivist):
    record = _manuscript()
    scan = _scan(record)

    response = _save(archivist_client, scan, f"  The council of {WORD} met.  ")
    assert response.status_code == 200
    assert response.data["ocr_status"] == "pending"
    assert response.data["ocr_status_label"] == "Pending review"
    assert response.data["transcript"] == f"The council of {WORD} met."

    api_client.force_authenticate(None)
    assert _search(api_client, WORD) == []
    assert api_client.get(f"{ITEMS}{record.pk}/").data["media"][0]["transcript"] == ""

    archivist_client.force_authenticate(archivist)
    approved = archivist_client.post(f"{OBJECTS}{scan.pk}/approve/")
    assert approved.status_code == 200
    assert approved.data["ocr_status"] == "approved"
    assert approved.data["ocr_reviewed_by_name"]
    assert approved.data["ocr_reviewed_at"]

    archivist_client.force_authenticate(None)
    assert _search(archivist_client, WORD) == [record.pk]
    media = archivist_client.get(f"{ITEMS}{record.pk}/").data["media"][0]
    assert WORD in media["transcript"]
    assert AuditRecord.objects.filter(action="archive.object.transcript_approved").exists()


@pytest.mark.django_db
def test_approved_text_goes_into_the_search_document(archivist_client, search_index):
    record = _manuscript()
    scan = _scan(record)
    _save(archivist_client, scan, f"Notes on {WORD}")
    archivist_client.post(f"{OBJECTS}{scan.pk}/approve/")
    assert WORD in search_index.documents[str(record.pk)]["transcripts"]

    # Changing the text sends it back to review and out of search.
    response = _save(archivist_client, scan, "Different notes")
    assert response.data["ocr_status"] == "pending"
    assert search_index.documents[str(record.pk)]["transcripts"] == ""


@pytest.mark.django_db
def test_replacing_the_file_sends_approved_text_back_to_review(
    archivist_client, api_client, search_index
):
    record = _manuscript()
    scan = _scan(record)
    _save(archivist_client, scan, f"Notes on {WORD}")
    archivist_client.post(f"{OBJECTS}{scan.pk}/approve/")

    new_scan = SimpleUploadedFile("page-2.png", PNG + b"", content_type="image/png")
    response = archivist_client.post(
        f"{OBJECTS}{scan.pk}/upload/", {"file": new_scan}, format="multipart"
    )
    assert response.status_code == 200
    assert response.data["ocr_status"] == "pending"
    assert response.data["ocr_reviewed_at"] is None
    assert response.data["transcript"] == f"Notes on {WORD}"  # kept, to review again
    assert search_index.documents[str(record.pk)]["transcripts"] == ""
    api_client.force_authenticate(None)
    assert _search(api_client, WORD) == []


@pytest.mark.django_db
def test_approving_needs_text(archivist_client):
    scan = _scan(_manuscript())
    assert archivist_client.post(f"{OBJECTS}{scan.pk}/approve/").status_code == 400
    assert _save(archivist_client, scan, "").data["ocr_status"] == "none"


@pytest.mark.django_db
def test_a_search_hit_never_reveals_text_the_reader_cannot_open(archivist_client, api_client):
    record = _manuscript(access_level=Resource.AccessLevel.RESTRICTED)
    scan = _scan(record)
    _save(archivist_client, scan, f"Private notes on {WORD}")
    archivist_client.post(f"{OBJECTS}{scan.pk}/approve/")

    api_client.force_authenticate(None)
    assert _search(api_client, WORD) == []
    assert api_client.get(f"{ITEMS}{record.pk}/").data["media"][0]["transcript"] == ""

    reader = make_user("review_reader")
    api_client.force_authenticate(reader)
    assert _search(api_client, WORD) == []

    librarian = make_user("review_lib", ROLE_LIBRARIAN)
    plan = make_plan(
        name="Researcher",
        slug="researcher",
        price=Decimal("500.00"),
        duration_months=12,
        restricted_archive_access=True,
    )
    request = membership.create_request(reader, plan)
    membership.record_payment(request, actor=librarian, method="cash", reference="R-9")
    membership.approve(request, actor=librarian)
    assert _search(api_client, WORD) == [record.pk]
    assert WORD in api_client.get(f"{ITEMS}{record.pk}/").data["media"][0]["transcript"]


@pytest.mark.django_db
def test_a_stricter_object_keeps_its_text_out_of_public_search(archivist_client, api_client):
    record = _manuscript()
    scan = _scan(record, access_level=Resource.AccessLevel.RESTRICTED)
    _save(archivist_client, scan, f"Notes on {WORD}")
    archivist_client.post(f"{OBJECTS}{scan.pk}/approve/")

    api_client.force_authenticate(None)
    assert _search(api_client, WORD) == []


@pytest.mark.django_db
def test_only_archivists_review_text_or_check_files(api_client):
    scan = _scan(_manuscript())
    api_client.force_authenticate(make_user("review_lib2", ROLE_LIBRARIAN))
    assert _save(api_client, scan, "text").status_code == 403
    assert api_client.post(f"{OBJECTS}{scan.pk}/approve/").status_code == 403
    assert api_client.post(f"{OBJECTS}{scan.pk}/fixity/").status_code == 403
    # Librarians may still read the object and its text.
    assert api_client.get(f"{OBJECTS}{scan.pk}/").status_code == 200

    api_client.force_authenticate(make_user("review_member"))
    assert api_client.get(f"{OBJECTS}{scan.pk}/").status_code == 403


@pytest.mark.django_db
def test_check_now_records_a_match_and_a_mismatch(archivist_client):
    scan = _scan(_manuscript())

    response = archivist_client.post(f"{OBJECTS}{scan.pk}/fixity/")
    assert response.status_code == 200
    assert response.data["fixity_ok"] is True
    assert response.data["fixity_checked_at"]

    FakeStorage.bodies[scan.object_key] = PNG + b"bit rot"
    response = archivist_client.post(f"{OBJECTS}{scan.pk}/fixity/")
    assert response.data["fixity_ok"] is False
    audit = AuditRecord.objects.filter(action="archive.object.fixity_checked").latest("id")
    assert audit.outcome == AuditOutcome.FAILURE


@pytest.mark.django_db
def test_check_now_without_a_file_or_storage(archivist_client):
    record = _manuscript()
    empty = DigitalObject.objects.create(
        identifier="DO-EMPTY1", resource=record, kind=DigitalObject.Kind.IMAGE
    )
    assert archivist_client.post(f"{OBJECTS}{empty.pk}/fixity/").status_code == 400

    scan = _scan(record)
    FakeStorage.fail = True
    assert archivist_client.post(f"{OBJECTS}{scan.pk}/fixity/").status_code == 503
    scan.refresh_from_db()
    assert scan.fixity_checked_at is None


@pytest.mark.django_db
def test_check_fixity_command_reports_mismatches():
    record = _manuscript()
    good = _scan(record)
    bad = _scan(record)
    FakeStorage.bodies[bad.object_key] = b"changed"

    out, err = StringIO(), StringIO()
    with pytest.raises(SystemExit) as exit_info:
        call_command("check_fixity", stdout=out, stderr=err)
    assert exit_info.value.code == 1
    assert "Checked 2 files: 1 mismatched" in out.getvalue()
    assert bad.identifier in err.getvalue()
    good.refresh_from_db()
    assert good.fixity_ok is True

    # Recently checked files are skipped with --older-than.
    out = StringIO()
    call_command("check_fixity", "--older-than", "1", stdout=out)
    assert "Checked 0 files" in out.getvalue()


@pytest.mark.django_db
def test_the_workspace_list_filters(archivist_client):
    letter = _manuscript(title="Letter from Finfinne")
    other = _manuscript(title="Map of Harar")
    pending = _scan(letter)
    failed = _scan(other, status=DigitalObject.Status.FAILED)
    _save(archivist_client, pending, "text")
    archivist_client.post(f"{OBJECTS}{pending.pk}/fixity/")

    def ids(**params):
        response = archivist_client.get(OBJECTS, params)
        assert response.status_code == 200
        return [row["id"] for row in response.data["results"]]

    assert ids(q="finfinne") == [pending.pk]
    assert ids(q=other.identifier) == [failed.pk]
    assert ids(status="failed") == [failed.pk]
    assert ids(ocr_status="pending") == [pending.pk]
    assert ids(fixity="ok") == [pending.pk]
    assert ids(fixity="unchecked") == [failed.pk]
    assert ids(kind="image") == [pending.pk, failed.pk]  # last changed first
    assert archivist_client.get(OBJECTS, {"fixity": "maybe"}).status_code == 400


@pytest.mark.django_db
def test_the_public_payload_carries_the_watermark_flag(api_client):
    record = _manuscript()
    scan = _scan(record)
    scan.watermark_required = True
    scan.save(update_fields=["watermark_required"])
    media = api_client.get(f"{ITEMS}{record.pk}/").data["media"][0]
    assert media["watermark_required"] is True
    assert "object_key" not in media and "sha256" not in media
