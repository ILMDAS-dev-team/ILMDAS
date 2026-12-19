"""Configurable catalogue taxonomy helpers.

The ``ResourceType`` and ``ResourceCategory`` tables hold the catalogue's vocabulary.
This module also carries the legacy defaults used only when those tables are still
empty (existing databases/tests) and by the development-only demo seed command.
"""

from __future__ import annotations

import contextlib
from typing import Any

# Legacy vocabulary, kept for databases created before the taxonomy tables existed.
LEGACY_TYPES: list[dict[str, Any]] = [
    {
        "code": "ebook",
        "name": "E-book",
        "is_physical": False,
        "is_digital": True,
        "allowed_formats": ["pdf", "epub"],
        "default_access_level": "public",
    },
    {
        "code": "book",
        "name": "Book",
        "is_physical": True,
        "is_digital": False,
        "allowed_formats": [],
        "default_access_level": "public",
    },
    {
        "code": "audiobook",
        "name": "Audiobook",
        "is_physical": False,
        "is_digital": True,
        "allowed_formats": ["audio"],
        "default_access_level": "public",
    },
    {
        "code": "journal",
        "name": "Journal",
        "is_physical": True,
        "is_digital": True,
        "allowed_formats": ["pdf"],
        "default_access_level": "public",
    },
    {
        "code": "article",
        "name": "Article",
        "is_physical": False,
        "is_digital": True,
        "allowed_formats": ["pdf"],
        "default_access_level": "member",
    },
    {
        "code": "thesis",
        "name": "Thesis",
        "is_physical": False,
        "is_digital": True,
        "allowed_formats": ["pdf"],
        "default_access_level": "member",
    },
    {
        "code": "report",
        "name": "Report",
        "is_physical": False,
        "is_digital": True,
        "allowed_formats": ["pdf"],
        "default_access_level": "public",
    },
    {
        "code": "manuscript",
        "name": "Manuscript",
        "is_physical": True,
        "is_digital": True,
        "allowed_formats": ["image", "pdf"],
        "default_access_level": "restricted",
    },
    {
        "code": "map",
        "name": "Map",
        "is_physical": True,
        "is_digital": True,
        "allowed_formats": ["image", "pdf"],
        "default_access_level": "public",
    },
    {
        "code": "video",
        "name": "Video",
        "is_physical": False,
        "is_digital": True,
        "allowed_formats": ["video"],
        "default_access_level": "public",
    },
    {
        "code": "audio",
        "name": "Audio",
        "is_physical": False,
        "is_digital": True,
        "allowed_formats": ["audio"],
        "default_access_level": "public",
    },
    {
        "code": "digital_object",
        "name": "Digital object",
        "is_physical": False,
        "is_digital": True,
        "allowed_formats": ["image", "pdf"],
        "default_access_level": "public",
    },
    {
        "code": "other",
        "name": "Other",
        "is_physical": True,
        "is_digital": True,
        "allowed_formats": [],
        "default_access_level": "public",
    },
]

LEGACY_CATEGORIES: list[dict[str, Any]] = [
    {"code": "computer_science", "name": "Computer science", "ddc_reference": "004"},
    {"code": "history", "name": "History", "ddc_reference": "900"},
    {"code": "literature", "name": "Literature", "ddc_reference": "800"},
    {"code": "science", "name": "Science", "ddc_reference": "500"},
    {"code": "social_sciences", "name": "Social sciences", "ddc_reference": "300"},
    {"code": "reference", "name": "Reference", "ddc_reference": "030"},
    {"code": "other", "name": "Other", "ddc_reference": "000"},
]

LEGACY_TYPE_MAP = {row["code"]: row for row in LEGACY_TYPES}
LEGACY_CATEGORY_MAP = {row["code"]: row for row in LEGACY_CATEGORIES}

LEGACY_TYPE_CHOICES = tuple((row["code"], row["name"]) for row in LEGACY_TYPES)
LEGACY_CATEGORY_CHOICES = tuple((row["code"], row["name"]) for row in LEGACY_CATEGORIES)


def configured_types():
    from .models import ResourceType

    return ResourceType.objects.all()


def configured_categories():
    from .models import ResourceCategory

    return ResourceCategory.objects.all()


def resource_type_options(*, active_only: bool = False) -> list[dict[str, Any]]:
    """Form/API options for resource types, falling back to legacy defaults."""
    configured = list(configured_types().order_by("sort_order", "id"))
    if configured:
        rows = [row for row in configured if row.active] if active_only else configured
        return [
            {
                "value": row.code,
                "label": row.name,
                "code": row.code,
                "name": row.name,
                "is_physical": row.is_physical,
                "is_digital": row.is_digital,
                "allowed_formats": list(row.allowed_formats or []),
                "default_access_level": row.default_access_level,
                "active": row.active,
                "sort_order": row.sort_order,
            }
            for row in rows
        ]
    result = []
    for row in LEGACY_TYPES:
        result.append(
            {
                "value": row["code"],
                "label": row["name"],
                "code": row["code"],
                "name": row["name"],
                "is_physical": row["is_physical"],
                "is_digital": row["is_digital"],
                "allowed_formats": list(row["allowed_formats"]),
                "default_access_level": row["default_access_level"],
                "active": True,
                "sort_order": 0,
            }
        )
    return result


def category_options(*, active_only: bool = False) -> list[dict[str, Any]]:
    configured = list(configured_categories().select_related("parent").order_by("sort_order", "id"))
    if configured:
        rows = [row for row in configured if row.active] if active_only else configured
        return [
            {
                "value": row.code,
                "label": row.name,
                "code": row.code,
                "name": row.name,
                "ddc_reference": row.ddc_reference,
                "parent": row.parent_id,
                "active": row.active,
                "sort_order": row.sort_order,
            }
            for row in rows
        ]
    return [
        {
            "value": row["code"],
            "label": row["name"],
            "code": row["code"],
            "name": row["name"],
            "ddc_reference": row["ddc_reference"],
            "parent": None,
            "active": True,
            "sort_order": 0,
        }
        for row in LEGACY_CATEGORIES
    ]


def known_resource_type_codes() -> set[str]:
    codes = {row["code"] for row in LEGACY_TYPES}
    codes.update(configured_types().values_list("code", flat=True))
    return codes


def known_category_codes() -> set[str]:
    codes = {row["code"] for row in LEGACY_CATEGORIES}
    codes.update(configured_categories().values_list("code", flat=True))
    return codes


def configured_type_for(code: str):
    if not code:
        return None
    from .models import ResourceType

    return ResourceType.objects.filter(code=code).first()


def configured_category_for(code: str):
    if not code:
        return None
    from .models import ResourceCategory

    return ResourceCategory.objects.filter(code=code).first()


def type_flags(resource) -> tuple[bool, bool]:
    """Physical/digital flags for a resource, from its configured type or legacy."""
    ref = getattr(resource, "resource_type_ref", None)
    if ref is None:
        try:
            ref = resource.resource_type_ref
        except Exception:
            ref = None
    if ref is not None:
        return bool(ref.is_physical), bool(ref.is_digital)
    legacy = LEGACY_TYPE_MAP.get(resource.resource_type)
    if legacy is None:
        return False, False
    return bool(legacy["is_physical"]), bool(legacy["is_digital"])


def resource_subject_codes(resource) -> set[str]:
    codes = {resource.category} if resource.category else set()
    if getattr(resource, "pk", None):
        with contextlib.suppress(Exception):
            codes.update(resource.categories.values_list("code", flat=True))
    return {code for code in codes if code}


def seed_reference_data(*, stdout=None) -> tuple[int, int]:
    """Create/update the catalog taxonomy rows. Idempotent, development/demo use."""
    from .models import ResourceCategory, ResourceType

    types_created = 0
    for order, row in enumerate(LEGACY_TYPES):
        _, created = ResourceType.objects.update_or_create(
            code=row["code"],
            defaults={
                "name": row["name"],
                "is_physical": row["is_physical"],
                "is_digital": row["is_digital"],
                "allowed_formats": row["allowed_formats"],
                "default_access_level": row["default_access_level"],
                "active": True,
                "sort_order": order,
            },
        )
        types_created += int(created)
    categories_created = 0
    for order, row in enumerate(LEGACY_CATEGORIES):
        _, created = ResourceCategory.objects.update_or_create(
            code=row["code"],
            defaults={
                "name": row["name"],
                "ddc_reference": row["ddc_reference"],
                "active": True,
                "sort_order": order,
            },
        )
        categories_created += int(created)
    if stdout is not None:
        stdout.write(
            f"Reference data ready: {types_created} resource type(s) and "
            f"{categories_created} category(ies) created."
        )
    return types_created, categories_created


def supports_format(resource_type, format_code: str) -> bool:
    """Whether a configured type allows a digital format/kind (empty = unrestricted)."""
    ref = getattr(resource_type, "resource_type_ref", None)
    if ref is None:
        return True
    allowed = ref.allowed_formats or []
    if not allowed:
        return True
    return format_code in allowed
