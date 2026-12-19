"""First-version e-book metadata: required, optional and system-generated fields."""

from __future__ import annotations

import hashlib
import io
import zipfile
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.accounts.constants import ROLE_DIGITAL_ARCHIVIST, ROLE_LIBRARIAN
from apps.accounts.testing import make_user
from apps.archive import services as archive_services
from apps.archive.models import DigitalObject
from apps.archive.testing import use_fake_storage
from apps.catalogue.access import can_read
from apps.catalogue.indexing import resource_document
from apps.catalogue.models import AuthorityRecord, Resource
from apps.membership import services as membership
from apps.membership.models import MembershipPlan
from apps.membership.testing import make_plan

RESOURCES = "/api/v1/catalogue/resources/"
OBJECTS = "/api/v1/archive/objects/"
ITEMS = "/api/v1/catalogue/items/"


def _payload(**overrides):
    data = {
        "title": "Barnoota Kompiitaraa",
        "creator": "Chaltu Bekele",
        "resource_type": "ebook",
        "publication_date": "2024-05-01",
        "language": "orm",
        "ownership": "library",
        "category": "other",
        "access_level": "public",
        "publisher": "IQQO Press",
        "publication_year": 2024,
        "acquisition_model": "purchased",
        "access_scope": "public",
        "vendor_url": "https://example.org/book.epub",
        "file_format": "epub",
        "description": "A first course.",
    }
    data.update(overrides)
    return data


_users = iter(range(1, 100_000))


def _librarian(api_client):
    user = make_user(f"lib_ebook_{next(_users)}", ROLE_LIBRARIAN)
    api_client.force_authenticate(user)
    return user


def _archivist(api_client):
    user = make_user(f"arch_ebook_{next(_users)}", ROLE_DIGITAL_ARCHIVIST)
    api_client.force_authenticate(user)
    return user


def _upload(client, resource, body, *, name, kind="pdf"):
    registered = client.post(OBJECTS, {"resource": resource.pk, "kind": kind}, format="json")
    assert registered.status_code == 201, registered.data
    uploaded = client.post(
        f"{OBJECTS}{registered.data['id']}/upload/",
        {"file": SimpleUploadedFile(name, body)},
        format="multipart",
    )
    assert uploaded.status_code == 200, uploaded.data
    return DigitalObject.objects.get(pk=uploaded.data["id"])


# ---- Required at registration ----


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("field", "overrides"),
    [
        ("creator", {"creator": ""}),
        ("language", {"language": ""}),
        ("publisher", {"publisher": ""}),
        (
            "publication_year",
            {"publication_year": None, "publication_date": ""},
        ),
        ("acquisition_model", {"acquisition_model": ""}),
        ("file_format", {"file_format": ""}),
    ],
)
def test_required_ebook_metadata_is_enforced_at_registration(api_client, field, overrides):
    _librarian(api_client)
    response = api_client.post(RESOURCES, _payload(**overrides), format="json")
    assert response.status_code == 400
    errors = response.data["errors"]
    assert field in errors


@pytest.mark.django_db
def test_access_scope_is_required_when_no_access_level_is_sent(api_client):
    _librarian(api_client)
    payload = _payload()
    payload.pop("access_scope")
    payload.pop("access_level")
    response = api_client.post(RESOURCES, payload, format="json")
    assert response.status_code == 400
    assert "access_scope" in response.data["errors"]


@pytest.mark.django_db
def test_registration_defaults_carrier_and_derives_scope_from_access_level(api_client):
    _librarian(api_client)
    payload = _payload(access_level="member", access_scope="", carrier="")
    payload.pop("carrier")
    response = api_client.post(RESOURCES, payload, format="json")
    assert response.status_code == 201, response.data
    assert response.data["carrier"] == Resource.Carrier.ONLINE_RESOURCE
    assert response.data["access_scope"] == Resource.AccessScope.REGISTERED_MEMBERS
    assert response.data["access_level"] == Resource.AccessLevel.MEMBER


@pytest.mark.django_db
def test_publication_year_is_inferred_from_publication_date_when_omitted(api_client):
    _librarian(api_client)
    response = api_client.post(
        RESOURCES,
        _payload(publication_year=None, publication_date="2021-06"),
        format="json",
    )
    assert response.status_code == 201, response.data
    assert response.data["publication_year"] == 2021


@pytest.mark.django_db
def test_invalid_ebook_metadata_is_rejected(api_client):
    _librarian(api_client)
    cases = [
        {"language": "fr", "publication_year": 99999, "file_format": "docx"},
        {"carrier": "scroll"},
        {"adquisition_model": "x"},
        {"wcag_level": "ZZ"},
        {"publication_year": 99},
    ]
    for overrides in cases:
        if "adquisition_model" in overrides:
            overrides = {"acquisition_model": "x"}
        response = api_client.post(RESOURCES, _payload(**overrides), format="json")
        assert response.status_code == 400, (overrides, response.data)


@pytest.mark.django_db
def test_iso_languages_are_configured(api_client):
    _librarian(api_client)
    response = api_client.get(f"{RESOURCES}metadata/")
    values = {row["value"] for row in response.data["languages"]}
    assert {"eng", "amh", "orm", "en", "am", "om"} <= values
    for lang in ("eng", "amh", "orm"):
        created = api_client.post(RESOURCES, _payload(language=lang), format="json")
        assert created.status_code == 201, created.data
        assert created.data["language"] == lang


# ---- Creators and authority records ----


@pytest.mark.django_db
def test_creators_have_roles_and_link_to_authority_records(api_client):
    _librarian(api_client)
    authority = AuthorityRecord.objects.create(name="Chaltu Bekele", sort_name="Bekele, Chaltu")
    response = api_client.post(
        RESOURCES,
        _payload(
            creator="Chaltu Bekele",
            creators=[
                {"name": "Chaltu Bekele", "role": "author"},
                {
                    "name": "Dawit Tesfaye",
                    "role": "editor",
                    "authority_record": authority.identifier,
                },
                {"name": "Hanna Girma", "role": "translator"},
            ],
        ),
        format="json",
    )
    assert response.status_code == 201, response.data
    creators = response.data["creators"]
    assert [row["role"] for row in creators] == ["author", "editor", "translator"]
    # Exact-name match links automatically; explicit identifiers/database ids also work.
    assert creators[0]["authority_record"] == authority.pk
    assert creators[0]["authority_record_name"] == "Chaltu Bekele"
    assert creators[1]["authority_record"] == authority.pk
    assert creators[2]["authority_record"] is None


@pytest.mark.django_db
def test_unknown_creator_role_and_authority_are_rejected(api_client):
    _librarian(api_client)
    bad_role = api_client.post(
        RESOURCES,
        _payload(creators=[{"name": "A", "role": "ghost"}]),
        format="json",
    )
    assert bad_role.status_code == 400
    bad_authority = api_client.post(
        RESOURCES,
        _payload(creators=[{"name": "A", "role": "author", "authority_record": "AUTH-NOPE"}]),
        format="json",
    )
    assert bad_authority.status_code == 400


# ---- Optional metadata, added later ----


@pytest.mark.django_db
def test_optional_ebook_metadata_can_be_saved_and_edited(api_client):
    _librarian(api_client)
    print_record = Resource.objects.create(
        identifier="RES-PRINT-1",
        title="Printed edition",
        resource_type=Resource.ResourceType.BOOK,
    )
    payload = _payload(
        subtitle="Jalqaba Hanga Har'aa",
        e_isbn="978-99944-0-000-1",
        doi="10.5555/ebook.2024",
        oclc_number="123456789",
        edition_statement="2nd ed.",
        lcsh_headings=["Oromo (African people) -- History", "Ethiopia -- History"],
        mesh_headings="Humans, Ethiopia",
        ddc_classification="963",
        lc_call_number="DT387.7 .B45 2024",
        summary="A concise history.",
        table_of_contents="1. Origins\n2. Modern era",
        related_print_record=print_record.pk,
        license_statement="Creative Commons Attribution 4.0",
        creative_commons_uri="https://creativecommons.org/licenses/by/4.0/",
        vendor_contract_id="CONTRACT-2024-07",
        concurrent_user_limit=3,
        loan_period_days=14,
        drm_enabled=True,
        offline_download_allowed=False,
        printing_allowed=True,
        copy_quota=20,
        embargo_start_date="2025-01-01",
        subscription_expiry_date="2027-12-31",
        screen_reader_ready=True,
        has_alt_text=True,
        tagged_pdf=True,
        wcag_level="AA",
        cover_image_reference="archive/covers/book.jpg",
    )
    response = api_client.post(RESOURCES, payload, format="json")
    assert response.status_code == 201, response.data
    data = response.data
    assert data["subtitle"] == "Jalqaba Hanga Har'aa"
    assert data["e_isbn"] == "978-99944-0-000-1"
    assert data["doi"] == "10.5555/ebook.2024"
    assert data["oclc_number"] == "123456789"
    assert data["edition_statement"] == "2nd ed."
    assert data["lcsh_headings"] == [
        "Oromo (African people) -- History",
        "Ethiopia -- History",
    ]
    assert data["mesh_headings"] == ["Humans", "Ethiopia"]
    assert data["ddc_classification"] == "963"
    assert data["lc_call_number"] == "DT387.7 .B45 2024"
    assert data["summary"] == "A concise history."
    assert data["table_of_contents"] == "1. Origins\n2. Modern era"
    assert data["related_print_record"] == print_record.pk
    assert data["license_statement"] == "Creative Commons Attribution 4.0"
    assert data["creative_commons_uri"] == "https://creativecommons.org/licenses/by/4.0/"
    assert data["vendor_contract_id"] == "CONTRACT-2024-07"
    assert data["concurrent_user_limit"] == 3
    assert data["loan_period_days"] == 14
    assert data["drm_enabled"] is True
    assert data["offline_download_allowed"] is False
    assert data["printing_allowed"] is True
    assert data["copy_quota"] == 20
    assert data["embargo_start_date"] == "2025-01-01"
    assert data["subscription_expiry_date"] == "2027-12-31"
    assert data["screen_reader_ready"] is True
    assert data["has_alt_text"] is True
    assert data["tagged_pdf"] is True
    assert data["wcag_level"] == "AA"

    updated = api_client.patch(
        f"{RESOURCES}{data['id']}/",
        {
            "subtitle": "Revised subtitle",
            "edition_statement": "3rd ed.",
            "embargo_start_date": "",
            "copy_quota": None,
            "file_format": "PDF/A",
        },
        format="json",
    )
    assert updated.status_code == 200, updated.data
    assert updated.data["subtitle"] == "Revised subtitle"
    assert updated.data["edition_statement"] == "3rd ed."
    assert updated.data["embargo_start_date"] is None
    assert updated.data["copy_quota"] is None
    assert updated.data["file_format"] == Resource.FileFormat.PDF_A


@pytest.mark.django_db
def test_extended_bibliographic_and_internal_metadata_roundtrip(api_client):
    _librarian(api_client)
    payload = _payload(
        place_of_publication="Finfinne",
        series_name="Oromia Studies",
        series_volume="4",
        tags="Oromo history, Gadaa, Oromo history",
        target_audience="Undergraduate students",
        reading_level="Introductory",
        accession_number="ACC-2024-0187",
        collection="Oromia Studies collection",
        acquisition_source="IQQO Press (vendor)",
        acquisition_cost="1250.50",
    )
    created = api_client.post(RESOURCES, payload, format="json")
    assert created.status_code == 201, created.data
    data = created.data
    assert data["place_of_publication"] == "Finfinne"
    assert data["series_name"] == "Oromia Studies"
    assert data["series_volume"] == "4"
    assert data["tags"] == ["Oromo history", "Gadaa"]
    assert data["target_audience"] == "Undergraduate students"
    assert data["reading_level"] == "Introductory"
    assert data["accession_number"] == "ACC-2024-0187"
    assert data["collection"] == "Oromia Studies collection"
    assert data["acquisition_source"] == "IQQO Press (vendor)"
    assert Decimal(str(data["acquisition_cost"])) == Decimal("1250.50")

    updated = api_client.patch(
        f"{RESOURCES}{data['id']}/",
        {"tags": ["Gadaa", "History"], "acquisition_cost": ""},
        format="json",
    )
    assert updated.status_code == 200, updated.data
    assert updated.data["tags"] == ["Gadaa", "History"]
    assert updated.data["acquisition_cost"] is None

    for bad_cost in ("-1", "12.345", "not-a-number", True):
        refused = api_client.patch(
            f"{RESOURCES}{data['id']}/", {"acquisition_cost": bad_cost}, format="json"
        )
        assert refused.status_code == 400, bad_cost
        assert "acquisition_cost" in refused.data["errors"]


@pytest.mark.django_db
def test_ownership_defaults_to_licensed_digital_for_ebooks(api_client):
    _librarian(api_client)
    payload = _payload()
    payload.pop("ownership")
    ebook = api_client.post(RESOURCES, payload, format="json")
    assert ebook.status_code == 201, ebook.data
    assert ebook.data["ownership"] == Resource.Ownership.LICENSED_DIGITAL
    assert ebook.data["ownership_label"] == "Licensed digital"

    book_payload = _payload(
        resource_type=Resource.ResourceType.BOOK,
        title="A printed book",
        vendor_url="",
        file_format="",
        access_scope="",
        acquisition_model="",
        publisher="",
        publication_year=None,
        publication_date="",
        language="",
        creator="",
    )
    book_payload.pop("ownership")
    book_payload.pop("carrier", None)
    book_payload["title"] = "A printed book"
    printed = api_client.post(RESOURCES, book_payload, format="json")
    assert printed.status_code == 201, printed.data
    assert printed.data["ownership"] == Resource.Ownership.LIBRARY


@pytest.mark.django_db
def test_text_public_detail_exposes_approved_extended_fields_only(api_client):
    _librarian(api_client)
    created = api_client.post(
        RESOURCES,
        _payload(
            place_of_publication="Finfinne",
            series_name="Oromia Studies",
            series_volume="4",
            tags=["Oromo history", "Gadaa"],
            target_audience="General readers",
            reading_level="Introductory",
            accession_number="ACC-2024-0187",
            collection="Oromia Studies collection",
            acquisition_source="IQQO Press (vendor)",
            acquisition_cost="1250.50",
        ),
        format="json",
    )
    assert created.status_code == 201, created.data
    published = api_client.post(f"{RESOURCES}{created.data['id']}/publish/")
    assert published.status_code == 200, published.data

    detail = api_client.get(f"{ITEMS}{created.data['id']}/")
    assert detail.status_code == 200, detail.data
    assert detail.data["place_of_publication"] == "Finfinne"
    assert detail.data["series_name"] == "Oromia Studies"
    assert detail.data["series_volume"] == "4"
    assert detail.data["tags"] == ["Oromo history", "Gadaa"]
    assert detail.data["target_audience"] == "General readers"
    assert detail.data["reading_level"] == "Introductory"
    for private in (
        "accession_number",
        "collection",
        "acquisition_source",
        "acquisition_cost",
        "vendor_url",
        "vendor_contract_id",
        "storage_object_key",
    ):
        assert private not in detail.data, private


@pytest.mark.django_db
def test_invalid_optional_metadata_is_rejected(api_client):
    _librarian(api_client)
    created = api_client.post(RESOURCES, _payload(), format="json")
    assert created.status_code == 201
    url = f"{RESOURCES}{created.data['id']}/"

    self_link = api_client.patch(url, {"related_print_record": created.data["id"]}, format="json")
    assert self_link.status_code == 400
    assert "related_print_record" in self_link.data["errors"]

    bad_year = api_client.patch(url, {"publication_year": 99999}, format="json")
    assert bad_year.status_code == 400


# ---- System-generated metadata ----


@pytest.mark.django_db
def test_system_metadata_is_derived_from_uploaded_pdf_and_read_only(api_client, monkeypatch):
    use_fake_storage(monkeypatch)
    librarian = _librarian(api_client)
    created = api_client.post(
        RESOURCES,
        _payload(vendor_url="", file_format="pdf"),
        format="json",
    )
    assert created.status_code == 201, created.data
    resource = Resource.objects.get(pk=created.data["id"])
    # The record starts with no file metadata.
    assert created.data["file_size"] is None
    assert created.data["file_sha256"] == ""
    assert created.data["pages"] is None
    assert created.data["scan_status"] == ""

    _archivist(api_client)
    pdf = b"%PDF-1.4\n1 0 obj<< /Type /Page >>endobj\n2 0 obj<< /Type /Page >>endobj\n%%EOF"
    obj = _upload(api_client, resource, pdf, name="book.pdf")

    api_client.force_authenticate(librarian)
    detail = api_client.get(f"{RESOURCES}{resource.pk}/")
    assert detail.status_code == 200
    data = detail.data
    assert data["storage_object_key"] == obj.object_key
    assert data["file_name"] == "book.pdf"
    assert data["file_mime"] == "application/pdf"
    assert data["file_size"] == len(pdf)
    assert data["file_sha256"] == hashlib.sha256(pdf).hexdigest()
    assert data["pages"] == 2
    assert data["reflowable"] is None
    assert data["scan_status"] == DigitalObject.ScanStatus.PENDING
    assert data["scan_status_label"] == "Not yet scanned"
    assert data["ocr_status"] == DigitalObject.OcrStatus.NONE
    assert data["fulltext_index_status"] == "none"
    assert data["created_by_name"] == librarian.get_username()
    assert data["updated_by_name"] == librarian.get_username()
    assert data["created_at"] and data["updated_at"]

    # Clients cannot overwrite system fields.
    forged = api_client.patch(
        f"{RESOURCES}{resource.pk}/",
        {
            "pages": 999,
            "file_size": 1,
            "file_sha256": "0" * 64,
            "scan_status": "clean",
            "storage_object_key": "forged",
            "identifier": "RES-FORGED",
        },
        format="json",
    )
    assert forged.status_code == 200
    assert forged.data["pages"] == 2
    assert forged.data["file_size"] == len(pdf)
    assert forged.data["file_sha256"] == hashlib.sha256(pdf).hexdigest()
    assert forged.data["storage_object_key"] == obj.object_key
    assert forged.data["identifier"] == created.data["identifier"]


@pytest.mark.django_db
def test_epub_reflowable_is_extracted_and_fixed_layout_detected(api_client, monkeypatch):
    use_fake_storage(monkeypatch)
    _librarian(api_client)
    created = api_client.post(RESOURCES, _payload(vendor_url="", file_format="epub"), format="json")
    assert created.status_code == 201, created.data
    resource = Resource.objects.get(pk=created.data["id"])
    _archivist(api_client)

    def epub(fixed: bool) -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
            layout = "pre-paginated" if fixed else "reflowable"
            archive.writestr(
                "OEBPS/content.opf",
                f'<package><metadata><meta property="rendition:layout">{layout}</meta>'
                "</metadata></package>",
            )
        return buffer.getvalue()

    flow_obj = _upload(api_client, resource, epub(False), name="flow.epub", kind="epub")
    assert flow_obj.reflowable is True
    _librarian(api_client)
    detail = api_client.get(f"{RESOURCES}{resource.pk}/")
    assert detail.data["reflowable"] is True
    assert detail.data["pages"] is None

    fixed = _payload(title="Fixed layout", vendor_url="", file_format="epub")
    fixed_response = api_client.post(RESOURCES, fixed, format="json")
    assert fixed_response.status_code == 201
    fixed_resource = Resource.objects.get(pk=fixed_response.data["id"])
    _archivist(api_client)
    fixed_obj = _upload(api_client, fixed_resource, epub(True), name="fixed.epub", kind="epub")
    assert fixed_obj.reflowable is False
    _librarian(api_client)
    fixed_detail = api_client.get(f"{RESOURCES}{fixed_resource.pk}/")
    assert fixed_detail.data["reflowable"] is False


# ---- Publishing gate ----


@pytest.mark.django_db
def test_ebook_needs_a_stored_file_or_vendor_url_to_publish(api_client):
    librarian = _librarian(api_client)
    created = api_client.post(RESOURCES, _payload(vendor_url="", file_format="pdf"), format="json")
    assert created.status_code == 201, created.data
    refused = api_client.post(f"{RESOURCES}{created.data['id']}/publish/")
    assert refused.status_code == 400
    assert "vendor_url" in refused.data["errors"]

    with_url = api_client.post(RESOURCES, _payload(), format="json")
    assert with_url.status_code == 201
    published = api_client.post(f"{RESOURCES}{with_url.data['id']}/publish/")
    assert published.status_code == 200
    assert published.data["status"] == Resource.ResourceStatus.PUBLISHED
    assert librarian.pk == Resource.objects.get(pk=with_url.data["id"]).updated_by_id


@pytest.mark.django_db
def test_unscanned_file_blocks_publishing_until_clean(api_client, monkeypatch):
    use_fake_storage(monkeypatch)
    _librarian(api_client)
    created = api_client.post(RESOURCES, _payload(vendor_url="", file_format="pdf"), format="json")
    assert created.status_code == 201, created.data
    resource = Resource.objects.get(pk=created.data["id"])
    archivist = _archivist(api_client)
    obj = _upload(api_client, resource, b"%PDF-1.4\n%%EOF", name="book.pdf")
    assert obj.scan_status == DigitalObject.ScanStatus.PENDING

    _librarian(api_client)
    refused = api_client.post(f"{RESOURCES}{resource.pk}/publish/")
    assert refused.status_code == 400
    assert refused.data["code"] == "scan_not_clean"

    archive_services.apply_scan_result(obj, status=DigitalObject.ScanStatus.CLEAN, actor=archivist)
    published = api_client.post(f"{RESOURCES}{resource.pk}/publish/")
    assert published.status_code == 200, published.data
    assert published.data["status"] == Resource.ResourceStatus.PUBLISHED


# ---- Access: acquisition model and access scope ----


def _published_ebook(**overrides) -> Resource:
    data = {
        "title": "Access test",
        "resource_type": Resource.ResourceType.EBOOK,
        "access_level": Resource.AccessLevel.PUBLIC,
        "status": Resource.ResourceStatus.PUBLISHED,
        "published_at": timezone.now(),
    }
    data.update(overrides)
    return Resource.objects.create(identifier=f"RES-ACC-{Resource.objects.count() + 1}", **data)


def _member_with_plan(username: str, plan: MembershipPlan, librarian):
    user = make_user(username, email=f"{username}@example.org")
    request = membership.create_request(user, plan)
    membership.record_payment(request, actor=librarian, method="cash", reference=f"R-{username}")
    membership.approve(request, actor=librarian)
    return user


@pytest.mark.django_db
def test_open_access_scope_rules():
    class Anonymous:
        is_authenticated = False
        is_superuser = False
        is_active = True

        def has_any_role(self, *roles):
            return False

    anonymous = Anonymous()
    public = _published_ebook(
        acquisition_model=Resource.AcquisitionModel.OPEN_ACCESS,
        access_scope=Resource.AccessScope.PUBLIC,
    )
    assert can_read(anonymous, public).allowed is True

    member_only = _published_ebook(
        acquisition_model=Resource.AcquisitionModel.OPEN_ACCESS,
        access_scope=Resource.AccessScope.REGISTERED_MEMBERS,
        access_level=Resource.AccessLevel.MEMBER,
    )
    denied = can_read(anonymous, member_only)
    assert (denied.allowed, denied.reason) == (False, "sign_in")

    reader = make_user("plain_reader", email="plain@example.org")
    assert can_read(reader, member_only).allowed is True

    staff_only = _published_ebook(
        acquisition_model=Resource.AcquisitionModel.OPEN_ACCESS,
        access_scope=Resource.AccessScope.STAFF_ONLY,
        access_level=Resource.AccessLevel.STAFF,
    )
    assert can_read(reader, staff_only).allowed is False
    librarian = make_user("lib_access", ROLE_LIBRARIAN)
    assert can_read(librarian, staff_only).allowed is True


@pytest.mark.django_db
def test_subscription_requires_an_active_membership_plan_regardless_of_subject():
    librarian = make_user("lib_access2", ROLE_LIBRARIAN)
    history_plan = make_plan(
        name="History plan",
        slug="history-plan-ebook",
        price=Decimal("100"),
        duration_months=12,
        covered_subjects=[Resource.Category.HISTORY],
    )
    member = _member_with_plan("sub_member", history_plan, librarian)
    anonymous = make_user("anon_sub", email="anon_sub@example.org")

    subscription = _published_ebook(
        acquisition_model=Resource.AcquisitionModel.SUBSCRIPTION,
        access_scope=Resource.AccessScope.REGISTERED_MEMBERS,
        access_level=Resource.AccessLevel.MEMBER,
        category=Resource.Category.SCIENCE,
    )
    assert can_read(anonymous, subscription).allowed is False
    assert can_read(member, subscription).allowed is True

    # A signed-in reader without a plan is refused a subscription title.
    no_plan = make_user("no_plan_sub", email="no_plan@example.org")
    decision = can_read(no_plan, subscription)
    assert (decision.allowed, decision.reason) == (False, "no_membership")

    purchased = _published_ebook(
        acquisition_model=Resource.AcquisitionModel.PURCHASED,
        access_scope=Resource.AccessScope.REGISTERED_MEMBERS,
        access_level=Resource.AccessLevel.MEMBER,
        category=Resource.Category.SCIENCE,
    )
    assert can_read(member, purchased).allowed is False
    assert can_read(member, purchased).reason == "not_in_plan"


@pytest.mark.django_db
def test_on_campus_scope_needs_a_restricted_plan(api_client):
    librarian = make_user("lib_access3", ROLE_LIBRARIAN)
    restricted_plan = make_plan(
        name="Restricted plan",
        slug="restricted-plan-ebook",
        price=Decimal("200"),
        duration_months=12,
        covered_subjects=[Resource.Category.HISTORY],
        restricted_archive_access=True,
    )
    restricted_member = _member_with_plan("restricted_member", restricted_plan, librarian)
    on_campus = _published_ebook(
        acquisition_model=Resource.AcquisitionModel.OPEN_ACCESS,
        access_scope=Resource.AccessScope.ON_CAMPUS_ONLY,
        access_level=Resource.AccessLevel.RESTRICTED,
    )
    assert can_read(restricted_member, on_campus).allowed is True
    plain = make_user("plain_campus", email="plain_campus@example.org")
    assert can_read(plain, on_campus).allowed is False


@pytest.mark.django_db
def test_public_listing_and_transcript_scope_follow_acquisition_rules(api_client, monkeypatch):
    use_fake_storage(monkeypatch)
    librarian = make_user("lib_access4", ROLE_LIBRARIAN)
    open_resource = _published_ebook(
        title="Open access",
        acquisition_model=Resource.AcquisitionModel.OPEN_ACCESS,
        access_scope=Resource.AccessScope.PUBLIC,
    )
    subscription = _published_ebook(
        title="Subscription only",
        acquisition_model=Resource.AcquisitionModel.SUBSCRIPTION,
        access_scope=Resource.AccessScope.REGISTERED_MEMBERS,
        access_level=Resource.AccessLevel.MEMBER,
    )
    for resource in (open_resource, subscription):
        obj = DigitalObject.objects.create(
            identifier=f"DO-ACC-{resource.pk}",
            resource=resource,
            kind=DigitalObject.Kind.PDF,
            status=DigitalObject.Status.COMPLETE,
            object_key=f"key-{resource.pk}",
            file_name="book.pdf",
            mime="application/pdf",
            size=10,
            sha256="0" * 64,
            uploaded_at=timezone.now(),
            ocr_status=DigitalObject.OcrStatus.APPROVED,
            transcript="unique hidden words",
        )
        assert obj.pk

    # Anonymous search sees the open-access transcript, but not the subscription one.
    open_hit = api_client.get(ITEMS, {"q": "unique hidden words"}).data
    assert [row["id"] for row in open_hit["results"]] == [open_resource.pk]

    # Public list marks the subscription record as sign-in needed.
    listing = {row["id"]: row["access"] for row in api_client.get(ITEMS).data["results"]}
    assert listing[open_resource.pk]["can_read"] is True
    assert listing[subscription.pk]["can_read"] is False
    assert listing[subscription.pk]["reason"] == "sign_in"
    assert librarian.pk


# ---- Search-index projection ----


@pytest.mark.django_db
def test_index_document_contains_only_approved_public_ebook_fields():
    resource = _published_ebook(
        title="Indexed e-book",
        subtitle="A subtitle",
        publisher="IQQO Press",
        place_of_publication="Finfinne",
        series_name="Oromia Studies",
        series_volume="4",
        tags=["Oromo history", "Gadaa"],
        target_audience="General readers",
        reading_level="Introductory",
        publication_year=2024,
        edition_statement="2nd ed.",
        e_isbn="978-1",
        doi="10.1/abc",
        oclc_number="42",
        lcsh_headings=["History"],
        mesh_headings=["Humans"],
        ddc_classification="963",
        lc_call_number="DT1",
        summary="Summary text",
        table_of_contents="Contents",
        license_statement="CC BY",
        creative_commons_uri="https://creativecommons.org/licenses/by/4.0/",
        wcag_level=Resource.WcagLevel.AA,
        vendor_url="https://vendor.example/private",
        vendor_contract_id="SECRET-CONTRACT",
        concurrent_user_limit=2,
        copy_quota=3,
        cover_image_reference="private/cover.jpg",
        accession_number="ACC-SECRET",
        collection="Private collection",
        acquisition_source="Private vendor",
        acquisition_cost=Decimal("99.00"),
    )
    document = resource_document(resource)
    for key in (
        "title",
        "subtitle",
        "publisher",
        "place_of_publication",
        "series_name",
        "series_volume",
        "tags",
        "target_audience",
        "reading_level",
        "publication_year",
        "edition_statement",
        "e_isbn",
        "doi",
        "oclc_number",
        "lcsh_headings",
        "mesh_headings",
        "ddc_classification",
        "lc_call_number",
        "summary",
        "table_of_contents",
        "license_statement",
        "creative_commons_uri",
        "wcag_level",
    ):
        assert key in document, key
    for private in (
        "vendor_url",
        "vendor_contract_id",
        "concurrent_user_limit",
        "copy_quota",
        "cover_image_reference",
        "accession_number",
        "collection",
        "acquisition_source",
        "acquisition_cost",
        "storage_object_key",
        "file_sha256",
        "created_by",
        "updated_by",
        "status",
    ):
        assert private not in document, private
