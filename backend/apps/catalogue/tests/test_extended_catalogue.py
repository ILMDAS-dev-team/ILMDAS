"""Configurable physical/digital resource model, material records and access (Tasks C/D)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.accounts.constants import ROLE_DIGITAL_ARCHIVIST, ROLE_LIBRARIAN, ROLE_MEMBER
from apps.accounts.testing import make_user
from apps.archive.models import DigitalObject
from apps.archive.testing import make_object, use_fake_storage
from apps.catalogue.models import (
    Article,
    Issue,
    Journal,
    Report,
    Resource,
    ResourceCategory,
    ResourceCreator,
    ResourceType,
    WorkflowStatus,
)
from apps.circulation.models import PhysicalItem
from apps.membership import services as membership
from apps.membership.testing import make_plan

RESOURCES = "/api/v1/catalogue/resources/"
ITEMS = "/api/v1/catalogue/items/"


def _payload(**overrides):
    data = {
        "title": "A catalogue record",
        "creator": "Author One",
        "resource_type": "book",
        "publication_date": "2020-01-02",
        "original_calendar_label": "2012-04-24 EC",
        "language": "en",
        "category": "history",
        "access_level": "public",
    }
    data.update(overrides)
    if data.get("resource_type") == Resource.ResourceType.EBOOK:
        data.setdefault("publisher", "IQQO Press")
        data.setdefault("publication_year", 2020)
        data.setdefault("acquisition_model", Resource.AcquisitionModel.PURCHASED)
        data.setdefault("file_format", Resource.FileFormat.EPUB)
        data.setdefault("vendor_url", "https://example.org/ebook.epub")
        if not data.get("access_scope"):
            data["access_scope"] = Resource.AccessScope.PUBLIC
    return data


@pytest.mark.django_db
def test_public_uuid_creators_and_all_acceptance_resource_types(api_client):
    ResourceCategory.objects.create(code="history", name="History")
    ResourceCategory.objects.create(code="reference", name="Reference")
    librarian = make_user("lib1", ROLE_LIBRARIAN)
    api_client.force_authenticate(librarian)

    physical_book = api_client.post(
        RESOURCES,
        _payload(
            resource_type="book",
            categories=["history", "reference"],
            creators=[
                {"name": "Author One", "role": "author"},
                {"name": "Editor Two", "role": "editor", "affiliation": "IQQO"},
            ],
        ),
        format="json",
    )
    assert physical_book.status_code == 201, physical_book.data
    assert physical_book.data["uuid"]
    assert physical_book.data["original_calendar_label"] == "2012-04-24 EC"
    assert physical_book.data["categories"] == ["history", "reference"]
    assert physical_book.data["creators"][0]["role"] == "author"
    assert len(physical_book.data["creators"]) == 2
    assert ResourceCreator.objects.filter(resource_id=physical_book.data["id"]).count() == 2
    book = Resource.objects.get(pk=physical_book.data["id"])
    assert book.is_physical and not book.is_digital
    assert list(book.categories.values_list("code", flat=True).order_by("code")) == [
        "history",
        "reference",
    ]

    copy = api_client.post(
        "/api/v1/circulation/items/",
        {"resource": book.pk, "call_number": "001 A", "location_room": "Main"},
        format="json",
    )
    assert copy.status_code == 201, copy.data
    assert copy.data["circulation_eligible"] is True

    digital_book = api_client.post(RESOURCES, _payload(resource_type="ebook"), format="json")
    assert digital_book.status_code == 201, digital_book.data
    digital = Resource.objects.get(pk=digital_book.data["id"])
    assert digital.is_digital and not digital.is_physical

    journal_response = api_client.post(
        RESOURCES,
        _payload(
            resource_type="journal",
            title="Journal of Oromo Studies",
            journal={"issn": "1234-5678", "publisher": "IQQO"},
        ),
        format="json",
    )
    assert journal_response.status_code == 201, journal_response.data
    journal = Journal.objects.get(resource_id=journal_response.data["id"])
    assert journal.issn == "1234-5678"
    assert journal_response.data["journal"]["issn"] == "1234-5678"
    issue = Issue.objects.create(
        journal=journal,
        title="vol 1 no 1",
        volume="1",
        issue_number="1",
        publication_date="2021-03",
        original_calendar_label="2013-07 EC",
    )

    article_response = api_client.post(
        RESOURCES,
        _payload(
            resource_type="article",
            title="Gadaa and democracy",
            article={
                "journal": journal.pk,
                "issue": issue.pk,
                "volume": "1",
                "issue_number": "1",
                "first_page": "10",
                "last_page": "22",
                "abstract": "An article.",
                "keywords": ["gadaa", "democracy"],
                "authors": ["Author One"],
                "peer_review_status": WorkflowStatus.SUBMITTED,
            },
        ),
        format="json",
    )
    assert article_response.status_code == 201, article_response.data
    article = Article.objects.get(resource_id=article_response.data["id"])
    assert article.issue_id == issue.pk
    assert article.peer_review_status == WorkflowStatus.SUBMITTED
    assert article_response.data["article"]["journal"] == journal.pk
    assert article_response.data["article"]["issue"] == issue.pk
    assert article_response.data["article"]["first_page"] == "10"

    first_report = api_client.post(
        RESOURCES,
        _payload(
            resource_type="report",
            title="Annual report 2021",
            report={
                "series": "Annual",
                "report_number": "AR-2021",
                "issuing_body": "IQQO",
                "period": "2021",
                "version": "1.0",
                "workflow_status": WorkflowStatus.PUBLISHED,
            },
        ),
        format="json",
    )
    assert first_report.status_code == 201, first_report.data
    first_report_row = Report.objects.get(resource_id=first_report.data["id"])
    assert first_report_row.report_number == "AR-2021"
    second_report = api_client.post(
        RESOURCES,
        _payload(
            resource_type="report",
            title="Annual report 2022",
            report={
                "series": "Annual",
                "report_number": "AR-2022",
                "supersedes": first_report_row.pk,
            },
        ),
        format="json",
    )
    assert second_report.status_code == 201, second_report.data
    assert second_report.data["report"]["supersedes"] == first_report_row.pk

    manuscript = api_client.post(
        RESOURCES, _payload(resource_type="manuscript", title="Old manuscript"), format="json"
    )
    assert manuscript.status_code == 201, manuscript.data
    audio = api_client.post(
        RESOURCES, _payload(resource_type="audio", title="Oral history"), format="json"
    )
    assert audio.status_code == 201, audio.data


@pytest.mark.django_db
def test_invalid_material_combinations_are_rejected(api_client):
    librarian = make_user("lib1", ROLE_LIBRARIAN)
    api_client.force_authenticate(librarian)
    for material, value in (
        ("journal", {"issn": "1234"}),
        ("article", {"abstract": "x"}),
        ("report", {"series": "x"}),
    ):
        response = api_client.post(
            RESOURCES,
            _payload(resource_type="ebook", **{material: value}),
            format="json",
        )
        assert response.status_code == 400
        assert material in response.data["errors"]


@pytest.mark.django_db
def test_physical_and_digital_capability_is_enforced_at_model_and_api_level(api_client):
    librarian = make_user("lib1", ROLE_LIBRARIAN)
    api_client.force_authenticate(librarian)
    ebook = Resource.objects.create(
        identifier="RES-E1",
        title="E-book",
        resource_type=Resource.ResourceType.EBOOK,
    )
    with pytest.raises(ValidationError):
        PhysicalItem.objects.create(resource=ebook)
    api_client.force_authenticate(librarian)
    refused_copy = api_client.post(
        "/api/v1/circulation/items/", {"resource": ebook.pk}, format="json"
    )
    assert refused_copy.status_code == 400
    assert refused_copy.data["code"] == "digital_only_not_loanable"

    book = Resource.objects.create(
        identifier="RES-B1", title="Book", resource_type=Resource.ResourceType.BOOK
    )
    archivist = make_user("arch1", ROLE_DIGITAL_ARCHIVIST)
    api_client.force_authenticate(archivist)
    refused_object = api_client.post(
        "/api/v1/archive/objects/",
        {"resource": book.pk, "kind": DigitalObject.Kind.PDF},
        format="json",
    )
    assert refused_object.status_code == 400
    assert "resource" in refused_object.data.get("errors", refused_object.data)

    audio = Resource.objects.create(
        identifier="RES-A1", title="Audio", resource_type=Resource.ResourceType.AUDIO
    )
    audio_obj = DigitalObject(
        resource=audio,
        identifier="DO-A1",
        kind=DigitalObject.Kind.AUDIO,
        format="mp3",
        watermark_required=True,
        ocr_status=DigitalObject.OcrStatus.NONE,
    )
    audio_obj.save()
    assert audio_obj.format == "mp3"
    assert DigitalObject._meta.get_field("watermark_required")
    assert (
        DigitalObject._meta.get_field("reference").related_model._meta.model_name
        == "objectreference"
    )


@pytest.mark.django_db
def test_custom_type_format_validation_and_retired_type(api_client):
    admin = make_user("admin1", "system_administrator")
    librarian = make_user("lib1", ROLE_LIBRARIAN)
    api_client.force_authenticate(admin)
    created_type = api_client.post(
        "/api/v1/catalogue/manage/types/",
        {
            "code": "podcast",
            "name": "Podcast",
            "is_physical": False,
            "is_digital": True,
            "allowed_formats": ["audio"],
        },
        format="json",
    )
    assert created_type.status_code == 201
    api_client.force_authenticate(librarian)
    resource_response = api_client.post(RESOURCES, _payload(resource_type="podcast"), format="json")
    assert resource_response.status_code == 201, resource_response.data
    resource = Resource.objects.get(pk=resource_response.data["id"])
    assert resource.resource_type_ref.code == "podcast"
    archivist = make_user("arch1", ROLE_DIGITAL_ARCHIVIST)
    api_client.force_authenticate(archivist)
    wrong = api_client.post(
        "/api/v1/archive/objects/",
        {"resource": resource.pk, "kind": DigitalObject.Kind.PDF},
        format="json",
    )
    assert wrong.status_code == 400
    allowed = api_client.post(
        "/api/v1/archive/objects/",
        {"resource": resource.pk, "kind": DigitalObject.Kind.AUDIO},
        format="json",
    )
    assert allowed.status_code == 201


@pytest.mark.django_db
def test_member_without_subject_grant_gets_403_on_direct_file_url_and_api(api_client, monkeypatch):
    use_fake_storage(monkeypatch)
    category = ResourceCategory.objects.create(code="custom_subject", name="Custom subject")
    other = ResourceCategory.objects.create(code="other_subject", name="Other subject")
    librarian = make_user("lib1", ROLE_LIBRARIAN)
    plan = make_plan(
        name="Custom plan",
        slug="custom-plan",
        price=Decimal("100"),
        duration_months=12,
        covered_subjects=[category.code],
    )
    member_user = make_user("member1", ROLE_MEMBER, email="member@example.org")
    request = membership.create_request(member_user, plan)
    membership.record_payment(request, actor=librarian, method="cash", reference="R-1")
    membership.approve(request, actor=librarian)

    allowed_resource = Resource.objects.create(
        identifier="RES-ALLOW",
        title="Allowed",
        resource_type=Resource.ResourceType.EBOOK,
        access_level=Resource.AccessLevel.MEMBER,
        category=other.code,
        status=Resource.ResourceStatus.PUBLISHED,
        published_at=timezone.now(),
    )
    allowed_resource.categories.add(other)
    denied_resource = Resource.objects.create(
        identifier="RES-DENY",
        title="Denied",
        resource_type=Resource.ResourceType.EBOOK,
        access_level=Resource.AccessLevel.MEMBER,
        category=other.code,
        status=Resource.ResourceStatus.PUBLISHED,
        published_at=timezone.now(),
    )
    denied_resource.categories.add(other)
    assert make_object(allowed_resource, b"%PDF-1.4\n%%EOF") is not None
    denied_obj = make_object(denied_resource, b"%PDF-1.4\n%%EOF")

    api_client.force_authenticate(member_user)
    detail = api_client.get(f"{ITEMS}{denied_resource.pk}/")
    assert detail.status_code == 200
    assert detail.data["access"]["can_read"] is False
    direct = api_client.get(f"{ITEMS}{denied_resource.pk}/media/{denied_obj.pk}/")
    assert direct.status_code == 403
    direct_read = api_client.get(f"{ITEMS}{denied_resource.pk}/read/")
    assert direct_read.status_code == 403

    # A resource whose configured category is covered by the member's plan opens.
    covered_resource = Resource.objects.create(
        identifier="RES-COVER",
        title="Covered",
        resource_type=Resource.ResourceType.EBOOK,
        access_level=Resource.AccessLevel.MEMBER,
        category=category.code,
        status=Resource.ResourceStatus.PUBLISHED,
        published_at=timezone.now(),
    )
    covered_resource.categories.add(category)
    covered_obj = make_object(covered_resource, b"%PDF-1.4\n%%EOF")
    assert (
        api_client.get(f"{ITEMS}{covered_resource.pk}/media/{covered_obj.pk}/").status_code == 200
    )


@pytest.mark.django_db
def test_public_filters_and_facets_follow_configured_type_flags(api_client):
    ResourceType.objects.create(
        code="book", name="Book", is_physical=True, is_digital=False, sort_order=1
    )
    ResourceType.objects.create(
        code="ebook", name="E-book", is_physical=False, is_digital=True, sort_order=2
    )
    ResourceType.objects.create(
        code="hybrid", name="Hybrid", is_physical=True, is_digital=True, sort_order=3
    )
    ResourceCategory.objects.create(code="history", name="History", sort_order=1)
    for idx, resource_type in enumerate(("book", "ebook", "hybrid")):
        resource = Resource.objects.create(
            identifier=f"RES-F{idx}",
            title=resource_type,
            resource_type=resource_type,
            category="history",
            status=Resource.ResourceStatus.PUBLISHED,
            published_at=timezone.now(),
        )
        resource.categories.add(ResourceCategory.objects.get(code="history"))

    physical = api_client.get(ITEMS, {"physical": "true"})
    assert physical.status_code == 200
    assert {row["resource_type"] for row in physical.data["results"]} == {"book", "hybrid"}
    digital = api_client.get(ITEMS, {"digital": "1"})
    assert {row["resource_type"] for row in digital.data["results"]} == {"ebook", "hybrid"}
    by_type = api_client.get(ITEMS, {"type": "hybrid"})
    assert [row["resource_type"] for row in by_type.data["results"]] == ["hybrid"]
    by_category = api_client.get(ITEMS, {"category": "history"})
    assert by_category.data["count"] == 3

    facets = api_client.get("/api/v1/catalogue/items/facets/")
    assert facets.status_code == 200
    assert facets.data["physical"] == {"book": 1, "hybrid": 1}
    assert facets.data["digital"] == {"ebook": 1, "hybrid": 1}
    assert facets.data["types"] == {"book": 1, "ebook": 1, "hybrid": 1}
    assert facets.data["categories"]["history"] == 3
    assert [row["code"] for row in facets.data["category_options"]] == ["history"]
