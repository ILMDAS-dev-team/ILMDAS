"""Configurable catalogue taxonomy: types, categories, options and dev seed."""

from __future__ import annotations

from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.test import override_settings

from apps.accounts.constants import (
    ROLE_DIGITAL_ARCHIVIST,
    ROLE_JOURNAL_EDITOR,
    ROLE_LIBRARIAN,
    ROLE_MEMBER,
    ROLE_SYSTEM_ADMINISTRATOR,
)
from apps.accounts.testing import make_user
from apps.audit.models import AuditRecord
from apps.catalogue.models import Resource, ResourceCategory, ResourceType

TYPES_URL = "/api/v1/catalogue/manage/types/"
CATEGORIES_URL = "/api/v1/catalogue/manage/categories/"
OPTIONS_URL = "/api/v1/catalogue/options/"
RESOURCES_URL = "/api/v1/catalogue/resources/"


def _actions() -> list[str]:
    return list(AuditRecord.objects.order_by("id").values_list("action", flat=True))


def _resource_payload(**overrides):
    data = {
        "title": "A thesis",
        "resource_type": "thesis",
        "language": "en",
        "category": "history",
        "access_level": "public",
    }
    data.update(overrides)
    return data


# ---- Resource types: administrator only ----


@pytest.mark.django_db
def test_admin_creates_edits_and_retires_a_type_with_audit(api_client):
    admin = make_user("admin1", ROLE_SYSTEM_ADMINISTRATOR)
    api_client.force_authenticate(admin)

    created = api_client.post(
        TYPES_URL,
        {
            "code": "thesis",
            "name": "Thesis",
            "is_physical": False,
            "is_digital": True,
            "allowed_formats": ["pdf"],
            "default_access_level": "member",
            "sort_order": 3,
        },
        format="json",
    )
    assert created.status_code == 201
    assert created.data["code"] == "thesis"
    assert created.data["active"] is True
    assert _actions() == ["catalogue.type.created"]

    updated = api_client.patch(
        f"{TYPES_URL}{created.data['id']}/", {"name": "Thesis / dissertation"}, format="json"
    )
    assert updated.status_code == 200
    assert updated.data["name"] == "Thesis / dissertation"

    retired = api_client.patch(
        f"{TYPES_URL}{created.data['id']}/", {"active": False}, format="json"
    )
    assert retired.status_code == 200
    assert retired.data["active"] is False
    assert _actions() == [
        "catalogue.type.created",
        "catalogue.type.updated",
        "catalogue.type.updated",
        "catalogue.type.retired",
    ]
    retirement = AuditRecord.objects.filter(action="catalogue.type.retired").get()
    assert retirement.object_type == "ResourceType"
    assert retirement.details["code"] == "thesis"
    assert ResourceType.objects.filter(pk=created.data["id"]).exists()
    assert api_client.delete(f"{TYPES_URL}{created.data['id']}/").status_code == 405


@pytest.mark.django_db
def test_type_code_is_immutable(api_client):
    admin = make_user("admin1", ROLE_SYSTEM_ADMINISTRATOR)
    resource_type = ResourceType.objects.create(code="thesis", name="Thesis")
    api_client.force_authenticate(admin)
    response = api_client.patch(
        f"{TYPES_URL}{resource_type.pk}/", {"code": "dissertation"}, format="json"
    )
    assert response.status_code == 400
    assert "code" in response.data["errors"]
    resource_type.refresh_from_db()
    assert resource_type.code == "thesis"


@pytest.mark.django_db
def test_type_requires_physical_or_digital(api_client):
    admin = make_user("admin1", ROLE_SYSTEM_ADMINISTRATOR)
    api_client.force_authenticate(admin)
    response = api_client.post(
        TYPES_URL,
        {"code": "nothing", "name": "Nothing", "is_physical": False, "is_digital": False},
        format="json",
    )
    assert response.status_code == 400
    assert "is_physical" in response.data["errors"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "roles",
    [(ROLE_LIBRARIAN,), (ROLE_DIGITAL_ARCHIVIST,), (ROLE_MEMBER,), ()],
)
def test_only_administrators_change_types(api_client, roles):
    api_client.force_authenticate(make_user("someone", *roles))
    response = api_client.post(TYPES_URL, {"code": "x", "name": "X"}, format="json")
    assert response.status_code == 403
    assert api_client.get(TYPES_URL).status_code == 403


# ---- Categories: catalogue staff only ----


@pytest.mark.django_db
def test_staff_creates_edits_and_retires_a_category_with_audit(api_client):
    librarian = make_user("lib1", ROLE_LIBRARIAN)
    api_client.force_authenticate(librarian)
    created = api_client.post(
        CATEGORIES_URL,
        {
            "code": "oromo_studies",
            "name": "Oromo studies",
            "ddc_reference": "305.896",
            "sort_order": 2,
        },
        format="json",
    )
    assert created.status_code == 201
    assert created.data["code"] == "oromo_studies"
    parent = api_client.post(
        CATEGORIES_URL,
        {"code": "humanities", "name": "Humanities"},
        format="json",
    )
    assert parent.status_code == 201
    child = api_client.patch(
        f"{CATEGORIES_URL}{created.data['id']}/",
        {"name": "Oromo studies and culture", "parent": parent.data["id"]},
        format="json",
    )
    assert child.status_code == 200
    assert child.data["parent"] == parent.data["id"]
    retired = api_client.patch(
        f"{CATEGORIES_URL}{created.data['id']}/", {"active": False}, format="json"
    )
    assert retired.status_code == 200
    assert _actions()[-1] == "catalogue.category.retired"
    assert "catalogue.category.updated" in _actions()
    assert ResourceCategory.objects.filter(pk=created.data["id"]).exists()


@pytest.mark.django_db
def test_category_code_is_immutable(api_client):
    librarian = make_user("lib1", ROLE_LIBRARIAN)
    category = ResourceCategory.objects.create(code="history", name="History")
    api_client.force_authenticate(librarian)
    response = api_client.patch(f"{CATEGORIES_URL}{category.pk}/", {"code": "past"}, format="json")
    assert response.status_code == 400
    assert "code" in response.data["errors"]


@pytest.mark.django_db
def test_category_parent_cannot_form_a_cycle(api_client):
    librarian = make_user("lib1", ROLE_LIBRARIAN)
    root = ResourceCategory.objects.create(code="root", name="Root")
    child = ResourceCategory.objects.create(code="child", name="Child", parent=root)
    api_client.force_authenticate(librarian)
    response = api_client.patch(f"{CATEGORIES_URL}{root.pk}/", {"parent": child.pk}, format="json")
    assert response.status_code == 400
    assert "parent" in response.data["errors"]


@pytest.mark.django_db
@pytest.mark.parametrize("roles", [(ROLE_JOURNAL_EDITOR,), (ROLE_MEMBER,), ()])
def test_only_catalogue_staff_change_categories(api_client, roles):
    api_client.force_authenticate(make_user("someone", *roles))
    response = api_client.post(CATEGORIES_URL, {"code": "x", "name": "X"}, format="json")
    assert response.status_code == 403


# ---- Using configured values ----


@pytest.mark.django_db
def test_configured_type_and_category_work_for_resource_creation(api_client):
    admin = make_user("admin1", ROLE_SYSTEM_ADMINISTRATOR)
    librarian = make_user("lib1", ROLE_LIBRARIAN)
    api_client.force_authenticate(admin)
    api_client.post(
        TYPES_URL,
        {
            "code": "thesis",
            "name": "Thesis",
            "is_physical": False,
            "is_digital": True,
            "allowed_formats": ["pdf"],
            "default_access_level": "member",
        },
        format="json",
    )
    api_client.post(
        CATEGORIES_URL,
        {"code": "oromo_studies", "name": "Oromo studies", "ddc_reference": "305.896"},
        format="json",
    )
    api_client.force_authenticate(librarian)
    response = api_client.post(
        RESOURCES_URL,
        _resource_payload(category="oromo_studies", access_level=None),
        format="json",
    )
    assert response.status_code == 400  # explicit null is not a valid choice
    payload = _resource_payload(category="oromo_studies")
    payload.pop("access_level")
    response = api_client.post(RESOURCES_URL, payload, format="json")
    assert response.status_code == 201
    assert response.data["resource_type"] == "thesis"
    assert response.data["resource_type_label"] == "Thesis"
    assert response.data["category"] == "oromo_studies"
    assert response.data["category_label"] == "Oromo studies"
    assert response.data["access_level"] == "member"
    assert response.data["categories"] == ["oromo_studies"]
    resource = Resource.objects.get(pk=response.data["id"])
    assert resource.resource_type_ref is not None
    assert resource.resource_type_ref.code == "thesis"
    assert resource.is_digital is True and resource.is_physical is False


@pytest.mark.django_db
def test_retired_category_cannot_be_assigned_but_remains_on_existing_record(api_client):
    librarian = make_user("lib1", ROLE_LIBRARIAN)
    category = ResourceCategory.objects.create(code="history", name="History")
    api_client.force_authenticate(librarian)
    created = api_client.post(RESOURCES_URL, _resource_payload(category="history"), format="json")
    assert created.status_code == 201
    category.active = False
    category.save()
    # New assignment is refused
    refused = api_client.post(
        RESOURCES_URL,
        _resource_payload(title="Another", category="history"),
        format="json",
    )
    assert refused.status_code == 400
    assert "category" in refused.data["errors"]
    # Editing the record without changing category keeps working
    kept = api_client.patch(
        f"{RESOURCES_URL}{created.data['id']}/", {"title": "Changed"}, format="json"
    )
    assert kept.status_code == 200
    kept_category = api_client.patch(
        f"{RESOURCES_URL}{created.data['id']}/", {"category": "history"}, format="json"
    )
    assert kept_category.status_code == 200


@pytest.mark.django_db
def test_public_options_excludes_retired_values(api_client):
    active = ResourceType.objects.create(code="thesis", name="Thesis", is_physical=False)
    ResourceType.objects.create(code="old", name="Old", active=False)
    ResourceCategory.objects.create(code="history", name="History")
    ResourceCategory.objects.create(code="old", name="Old", active=False)

    response = api_client.get(OPTIONS_URL)
    assert response.status_code == 200
    assert [row["code"] for row in response.data["types"]] == [active.code]
    assert [row["code"] for row in response.data["categories"]] == ["history"]
    assert response.data["facets"]["types"][0]["code"] == "thesis"


@pytest.mark.django_db
def test_options_fall_back_to_legacy_values_only_when_tables_are_empty(api_client):
    response = api_client.get(OPTIONS_URL)
    assert response.status_code == 200
    assert any(row["code"] == "ebook" for row in response.data["types"])
    ResourceType.objects.create(code="thesis", name="Thesis", active=False)
    # Configured but all retired: no legacy fallback.
    response = api_client.get(OPTIONS_URL)
    assert response.data["types"] == []


# ---- Development-only seed ----


@pytest.mark.django_db
@override_settings(DEBUG=False)
def test_taxonomy_seed_refuses_non_debug():
    with pytest.raises(CommandError):
        call_command("seed_catalogue_taxonomy")


@pytest.mark.django_db
@override_settings(DEBUG=True, ENVIRONMENT="production")
def test_taxonomy_seed_refuses_production():
    with pytest.raises(CommandError):
        call_command("seed_catalogue_taxonomy")


@pytest.mark.django_db
@override_settings(DEBUG=True, ENVIRONMENT="test")
def test_taxonomy_seed_is_idempotent():
    out = StringIO()
    call_command("seed_catalogue_taxonomy", stdout=out)
    first_types = ResourceType.objects.count()
    first_categories = ResourceCategory.objects.count()
    assert first_types > 0 and first_categories > 0
    call_command("seed_catalogue_taxonomy", stdout=out)
    assert ResourceType.objects.count() == first_types
    assert ResourceCategory.objects.count() == first_categories
