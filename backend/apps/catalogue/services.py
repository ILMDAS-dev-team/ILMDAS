"""Catalogue resource rules: stable identifiers, creation, update and audit (ILMDAS-37).

E-books are the current focus; catalogue fields will be customised later.
"""

from __future__ import annotations

import uuid
from decimal import Decimal, InvalidOperation
from typing import Any, NoReturn

from django.core.files.uploadedfile import UploadedFile
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.models import record_audit_event
from apps.core.content_type import detect_mime_type
from apps.core.exceptions import ScanRequiredError, ServiceUnavailable
from apps.core.scanner import MalwareScanStatus, scan_object
from apps.core.storage import ObjectStorage, ObjectStorageError

from .constants import RESOURCE_IDENTIFIER_PREFIX
from .indexing import index_resource
from .models import (
    Article,
    AuthorityRecord,
    Issue,
    Journal,
    Report,
    Resource,
    ResourceCategory,
    ResourceCreator,
    ResourceType,
    WorkflowStatus,
)
from .taxonomy import LEGACY_CATEGORY_MAP, LEGACY_TYPE_MAP

EDITABLE_FIELDS = (
    "title",
    "subtitle",
    "creator",
    "resource_type",
    "publication_date",
    "original_calendar_label",
    "language",
    "ownership",
    "category",
    "access_level",
    "access_scope",
    "description",
    "carrier",
    "publisher",
    "publication_year",
    "acquisition_model",
    "vendor_url",
    "file_format",
    "place_of_publication",
    "series_name",
    "series_volume",
    "e_isbn",
    "doi",
    "oclc_number",
    "edition_statement",
    "lcsh_headings",
    "mesh_headings",
    "tags",
    "target_audience",
    "reading_level",
    "ddc_classification",
    "lc_call_number",
    "summary",
    "table_of_contents",
    "related_print_record",
    "license_statement",
    "creative_commons_uri",
    "vendor_contract_id",
    "concurrent_user_limit",
    "loan_period_days",
    "drm_enabled",
    "offline_download_allowed",
    "printing_allowed",
    "copy_quota",
    "embargo_start_date",
    "subscription_expiry_date",
    "screen_reader_ready",
    "has_alt_text",
    "tagged_pdf",
    "wcag_level",
    "cover_image_reference",
    "accession_number",
    "collection",
    "acquisition_source",
    "acquisition_cost",
)

SCOPE_TO_LEVEL = {
    Resource.AccessScope.PUBLIC: Resource.AccessLevel.PUBLIC,
    Resource.AccessScope.REGISTERED_MEMBERS: Resource.AccessLevel.MEMBER,
    Resource.AccessScope.ON_CAMPUS_ONLY: Resource.AccessLevel.RESTRICTED,
    Resource.AccessScope.STAFF_ONLY: Resource.AccessLevel.STAFF,
}
LEVEL_TO_SCOPE = {value: key for key, value in SCOPE_TO_LEVEL.items()}
FILE_FORMAT_ALIASES = {
    "pdf/a": Resource.FileFormat.PDF_A,
    "pdf-a": Resource.FileFormat.PDF_A,
    "pdfa": Resource.FileFormat.PDF_A,
    "pdf_a": Resource.FileFormat.PDF_A,
    "epub": Resource.FileFormat.EPUB,
    "pdf": Resource.FileFormat.PDF,
    "other": Resource.FileFormat.OTHER,
}

COVER_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MAX_COVER_BYTES = 2 * 1024 * 1024


def new_resource_identifier() -> str:
    """An opaque, unique identifier that is never reused.

    A UUID is used instead of a counter so a removed record can never free its
    identifier for a later resource.
    """
    return f"{RESOURCE_IDENTIFIER_PREFIX}-{uuid.uuid4().hex}"


def _audit(action: str, actor: Any, resource: Resource, request: Any, **details: Any) -> None:
    record_audit_event(
        action=action,
        actor=actor,
        object_type="Resource",
        object_id=str(resource.pk),
        details={
            "identifier": resource.identifier,
            "resource_type": resource.resource_type,
            "access_level": resource.access_level,
            "status": resource.status,
            **details,
        },
        request=request,
    )


def _field_error(field: str, message: str) -> NoReturn:
    raise ValidationError({field: [message]})


def _resolve_type(code: str, current: Resource | None = None) -> ResourceType | None:
    """Validate a resource type code and return its configured row when it exists."""
    if not code:
        _field_error("resource_type", "Choose a resource type.")
    configured = ResourceType.objects.filter(code=code).first()
    if configured is not None:
        if not configured.active and (current is None or current.resource_type != code):
            _field_error("resource_type", "This resource type is retired.")
        return configured
    if code in LEGACY_TYPE_MAP:
        return None
    _field_error("resource_type", "Choose a configured resource type.")


def _resolve_category(
    value: Any, current: Resource | None = None, *, field: str = "category"
) -> ResourceCategory | None:
    """Validate a category code or row; retired categories cannot be newly assigned."""
    if value in (None, ""):
        return None
    row: ResourceCategory | None
    if isinstance(value, ResourceCategory):
        row = value
    else:
        raw = str(value)
        row = ResourceCategory.objects.filter(code=raw).first()
        if row is None and raw.isdigit():
            row = ResourceCategory.objects.filter(pk=int(raw)).first()
        if row is None:
            if raw in LEGACY_CATEGORY_MAP:
                return None
            _field_error(field, f"Unknown category: {raw}.")
    if not row.active:
        current_codes: set[str] = set()
        if current is not None and current.pk:
            current_codes = {
                *current.categories.values_list("code", flat=True),
                current.category,
            }
        if row.code not in current_codes:
            _field_error(field, "This category is retired.")
    return row


def _resolve_categories(
    values: list[Any] | None, current: Resource | None = None
) -> tuple[list[ResourceCategory], list[str]]:
    rows: list[ResourceCategory] = []
    legacy_codes: list[str] = []
    for value in values or []:
        raw = value.pk if isinstance(value, ResourceCategory) else value
        row = _resolve_category(raw, current, field="categories")
        if row is not None:
            if row not in rows:
                rows.append(row)
        elif str(raw) in LEGACY_CATEGORY_MAP:
            legacy_codes.append(str(raw))
        else:
            # A positional integer id must resolve to a configured category.
            if isinstance(raw, int) or str(raw).isdigit():
                _field_error("categories", "Unknown category.")
            if str(raw) not in LEGACY_CATEGORY_MAP:
                _field_error("categories", f"Unknown category: {raw}.")
    return rows, legacy_codes


def _resolve_authority(value: Any) -> AuthorityRecord | None:
    if value in (None, "", False):
        return None
    if isinstance(value, AuthorityRecord):
        return value
    raw = str(value).strip()
    if not raw:
        return None
    row = AuthorityRecord.objects.filter(identifier=raw).first()
    if row is None and raw.isdigit():
        row = AuthorityRecord.objects.filter(pk=int(raw)).first()
    if row is None:
        _field_error("creators", f"Unknown authority record: {raw}.")
    return row


def _check_creator_data(creators: Any) -> list[dict[str, Any]]:
    if creators is None:
        return []
    if not isinstance(creators, list):
        _field_error("creators", "Enter a list of creators.")
    cleaned: list[dict[str, Any]] = []
    for index, item in enumerate(creators):
        if not isinstance(item, dict):
            _field_error("creators", "Each creator needs a name and role.")
        name = str(item.get("name", "")).strip()
        if not name:
            _field_error("creators", "Enter a name for every creator.")
        role = item.get("role") or ResourceCreator.Role.AUTHOR
        if role not in ResourceCreator.Role.values:
            _field_error("creators", f"Unknown creator role: {role}.")
        raw_authority = item.get("authority_record")
        if raw_authority is None:
            raw_authority = item.get("authority_record_id", item.get("authority_id"))
        authority = _resolve_authority(raw_authority)
        if authority is None:
            # Link by exact name when the authority file already has a match.
            matches = list(AuthorityRecord.objects.filter(name=name)[:2])
            authority = matches[0] if len(matches) == 1 else None
        cleaned.append(
            {
                "name": name,
                "role": role,
                "affiliation": str(item.get("affiliation", "") or "")[:255],
                "authority_record": authority,
                "sort_order": item.get("sort_order", index),
            }
        )
    return cleaned


def _normalise_headings(value: Any, field: str) -> list[str]:
    if value in (None, ""):
        return []
    if isinstance(value, str):
        items = [part.strip() for part in value.split(",")]
    elif isinstance(value, list):
        if not all(isinstance(item, str) for item in value):
            _field_error(field, "Enter a list of headings.")
        items = [item.strip() for item in value]
    else:
        _field_error(field, "Enter a list of headings.")
    return [item for item in items if item]


def _normalise_tags(value: Any) -> list[str]:
    """Free-text tags: plain words, kept separate from controlled headings."""
    if value in (None, ""):
        return []
    if isinstance(value, str):
        items = [part.strip() for part in value.replace("\n", ",").split(",")]
    elif isinstance(value, list):
        if not all(isinstance(item, str) for item in value):
            _field_error("tags", "Enter a list of tags.")
        items = [item.strip() for item in value]
    else:
        _field_error("tags", "Enter a list of tags.")
    cleaned: list[str] = []
    for item in items:
        if item and item not in cleaned:
            cleaned.append(item)
    return cleaned


def _validate_optional_extended(payload: dict[str, Any]) -> None:
    """Validate optional fields shared by every resource type."""
    if "tags" in payload:
        payload["tags"] = _normalise_tags(payload["tags"])
    if "acquisition_cost" in payload:
        value = payload["acquisition_cost"]
        if value in (None, ""):
            payload["acquisition_cost"] = None
        else:
            if isinstance(value, bool):
                _field_error("acquisition_cost", "Enter a valid cost, for example 1250.00.")
            try:
                cost = Decimal(str(value))
            except (InvalidOperation, ValueError):
                _field_error("acquisition_cost", "Enter a valid cost, for example 1250.00.")
            if not cost.is_finite() or cost < 0:
                _field_error("acquisition_cost", "Enter a non-negative cost.")
            exponent = cost.normalize().as_tuple().exponent
            if isinstance(exponent, int) and exponent < -2:
                _field_error("acquisition_cost", "Enter at most two decimal places.")
            payload["acquisition_cost"] = cost


def _normalise_file_format(value: Any) -> str:
    if value in (None, ""):
        return ""
    raw = str(value).strip().lower()
    code = FILE_FORMAT_ALIASES.get(raw)
    if code is None:
        _field_error(
            "file_format",
            "Choose epub, pdf or pdf_a (PDF/A), or other.",
        )
    return code


def _resolve_related_print(value: Any, current: Resource | None = None) -> Resource | None:
    if value in (None, ""):
        return None
    row: Resource | None
    if isinstance(value, Resource):
        row = value
    else:
        raw = str(value).strip()
        if not raw or isinstance(value, bool):
            _field_error("related_print_record", "Enter a print record ID.")
        row = Resource.objects.filter(pk=int(raw)).first() if raw.isdigit() else None
        if row is None:
            _field_error("related_print_record", "Unknown print record.")
    if current is not None and current.pk and row.pk == current.pk:
        _field_error("related_print_record", "A record cannot be its own print copy.")
    return row


def _sync_access_scope(
    payload: dict[str, Any], *, current: Resource | None = None, required: bool = False
) -> None:
    """Keep the e-book access scope and the legacy access level in step."""
    has_scope = "access_scope" in payload and payload["access_scope"] not in (None, "")
    has_level = "access_level" in payload and payload["access_level"] not in (None, "")
    if has_scope:
        scope = payload["access_scope"]
        if scope not in SCOPE_TO_LEVEL:
            _field_error("access_scope", "Choose a valid access scope.")
        mapped = SCOPE_TO_LEVEL[scope]
        if has_level and payload["access_level"] != mapped:
            _field_error("access_scope", "The access scope and access level do not match.")
        payload["access_level"] = mapped
    elif has_level:
        level = payload["access_level"]
        if level not in LEVEL_TO_SCOPE:
            _field_error("access_level", "Choose a valid access level.")
        payload["access_scope"] = LEVEL_TO_SCOPE[level]
    elif required and current is None:
        _field_error("access_scope", "Choose an access scope.")
    elif (
        current is not None and not current.access_scope and current.access_level in LEVEL_TO_SCOPE
    ):
        # Existing records get the matching scope when first edited while current.
        pass


def _validate_ebook_payload(
    payload: dict[str, Any],
    *,
    resource_type: str,
    current: Resource | None = None,
    creators_provided: bool = False,
    creators: list[dict[str, Any]] | None = None,
) -> None:
    """First-version e-book registration rules and optional metadata checks.

    Required fields are enforced when creating an e-book; edits validate whatever is
    supplied so existing records can still be maintained without re-entering all
    metadata at once.
    """
    is_creating = current is None
    is_ebook = resource_type == Resource.ResourceType.EBOOK
    if "carrier" in payload and payload["carrier"] in (None, ""):
        payload["carrier"] = Resource.Carrier.ONLINE_RESOURCE
    if "carrier" in payload and payload["carrier"] not in Resource.Carrier.values:
        _field_error("carrier", "Choose text, computer or online_resource.")
    if "file_format" in payload:
        payload["file_format"] = _normalise_file_format(payload["file_format"])
        if payload["file_format"] and payload["file_format"] not in Resource.FileFormat.values:
            _field_error("file_format", "Choose a valid file format.")
    for field in ("lcsh_headings", "mesh_headings"):
        if field in payload:
            payload[field] = _normalise_headings(payload[field], field)
    if "related_print_record" in payload:
        payload["related_print_record"] = _resolve_related_print(
            payload["related_print_record"], current
        )
    if "publication_year" in payload and payload["publication_year"] is not None:
        year_value = payload["publication_year"]
        if (
            isinstance(year_value, bool)
            or not isinstance(year_value, int)
            or not 1000 <= year_value <= 9999
        ):
            _field_error("publication_year", "Enter a four-digit publication year.")
    if (
        "wcag_level" in payload
        and payload["wcag_level"]
        and payload["wcag_level"] not in Resource.WcagLevel.values
    ):
        _field_error("wcag_level", "Choose A, AA or AAA.")
    if (
        "acquisition_model" in payload
        and payload["acquisition_model"]
        and payload["acquisition_model"] not in Resource.AcquisitionModel.values
    ):
        _field_error("acquisition_model", "Choose a valid acquisition model.")
    if is_ebook:
        _sync_access_scope(payload, current=current, required=is_creating)
    if not is_ebook:
        return
    if is_creating:
        # Required-at-registration e-book metadata. Values already supplied are
        # validated above; now make sure nothing required is missing.
        if not payload.get("creator") and not creators:
            _field_error("creator", "Add at least one creator for an e-book.")
        if not payload.get("language"):
            _field_error("language", "Choose the language of the e-book.")
        if not payload.get("carrier"):
            payload["carrier"] = Resource.Carrier.ONLINE_RESOURCE
        if not str(payload.get("publisher", "")).strip():
            _field_error("publisher", "Enter the publisher.")
        if payload.get("publication_year") in (None, ""):
            date = str(payload.get("publication_date", "") or "")
            if len(date) >= 4 and date[:4].isdigit():
                year = int(date[:4])
                payload["publication_year"] = year
            else:
                _field_error("publication_year", "Enter the publication year.")
            if not 1000 <= year <= 9999:
                _field_error("publication_year", "Enter a four-digit publication year.")
        if not payload.get("acquisition_model"):
            _field_error("acquisition_model", "Choose an acquisition model.")
        if not payload.get("file_format"):
            _field_error("file_format", "Choose the file format.")
    else:
        # Updates only validate what the caller supplied. A required value that a
        # legacy record never had stays blank until filled; an existing value is
        # never silently cleared.
        current_creators = (
            current.creators.exists()
            if current is not None and current.pk is not None
            else bool(current and current.creator)
        )
        if (
            ("creator" in payload or creators_provided)
            and not str(payload.get("creator", "")).strip()
            and not creators
            and current_creators
        ):
            _field_error("creator", "Add at least one creator for an e-book.")
        if "language" in payload and not payload.get("language") and current and current.language:
            _field_error("language", "Choose the language of the e-book.")
        if (
            "publisher" in payload
            and not str(payload.get("publisher", "")).strip()
            and current
            and current.publisher
        ):
            _field_error("publisher", "Enter the publisher.")
        if (
            "publication_year" in payload
            and payload.get("publication_year") in (None, "")
            and current
            and current.publication_year is not None
        ):
            _field_error("publication_year", "Enter the publication year.")
        if (
            "acquisition_model" in payload
            and not payload.get("acquisition_model")
            and current
            and current.acquisition_model
        ):
            _field_error("acquisition_model", "Choose an acquisition model.")
        if (
            "file_format" in payload
            and not payload.get("file_format")
            and current
            and current.file_format
        ):
            _field_error("file_format", "Choose a file format.")


def _create_creators(resource: Resource, creators: list[dict[str, Any]]) -> None:
    for row in creators:
        ResourceCreator.objects.create(resource=resource, **row)


def _material_matches(resource_type: str, material: str) -> bool:
    expected = {
        "journal": "journal",
        "article": "article",
        "report": "report",
    }[material]
    return resource_type == expected


def _validate_material_data(
    resource: Resource,
    *,
    resource_type: str,
    journal_data: dict[str, Any] | None,
    article_data: dict[str, Any] | None,
    report_data: dict[str, Any] | None,
) -> None:
    # Only configured/legacy journal, article and report types may carry their
    # structured material. A custom type cannot silently take another's fields.
    for material, payload in (
        ("journal", journal_data),
        ("article", article_data),
        ("report", report_data),
    ):
        if payload is not None and not _material_matches(resource_type, material):
            _field_error(
                material, f"A {material} record is only valid for the matching resource type."
            )
    if resource.pk:
        for model, material in (
            (Journal, "journal"),
            (Article, "article"),
            (Report, "report"),
        ):
            if model.objects.filter(resource_id=resource.pk).exists() and not _material_matches(
                resource_type, material
            ):
                _field_error(
                    "resource_type",
                    f"This resource already has {material} material.",
                )


def _sync_material(
    resource: Resource,
    *,
    resource_type: str,
    journal_data: dict[str, Any] | None,
    article_data: dict[str, Any] | None,
    report_data: dict[str, Any] | None,
) -> None:
    if resource_type != "journal" and hasattr(resource, "journal"):
        Journal.objects.filter(resource=resource).delete()
    if resource_type != "article" and hasattr(resource, "article"):
        Article.objects.filter(resource=resource).delete()
    if resource_type != "report" and hasattr(resource, "report"):
        Report.objects.filter(resource=resource).delete()

    if journal_data is not None:
        journal = getattr(resource, "journal", None)
        if journal is None:
            Journal.objects.create(resource=resource, **journal_data)
        else:
            for key, value in journal_data.items():
                setattr(journal, key, value)
            journal.save()
    elif resource_type == "journal" and not Journal.objects.filter(resource=resource).exists():
        Journal.objects.create(resource=resource)

    if article_data is not None:
        article = getattr(resource, "article", None)
        if article is None:
            Article.objects.create(resource=resource, **article_data)
        else:
            for key, value in article_data.items():
                setattr(article, key, value)
            article.save()
    elif resource_type == "article" and not Article.objects.filter(resource=resource).exists():
        Article.objects.create(resource=resource)

    if report_data is not None:
        report = getattr(resource, "report", None)
        if report is None:
            Report.objects.create(resource=resource, **report_data)
        else:
            for key, value in report_data.items():
                setattr(report, key, value)
            report.save()
    elif resource_type == "report" and not Report.objects.filter(resource=resource).exists():
        Report.objects.create(resource=resource)


def _pop_material_data(data: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key in ("journal", "article", "report"):
        if key in data:
            value = data.pop(key)
            if value is not None:
                if not isinstance(value, dict):
                    _field_error(key, "Enter an object of fields.")
                result[key] = dict(value)
    return result


def _cleaned_material(name: str, payload: dict[str, Any] | None) -> dict[str, Any] | None:
    if payload is None:
        return None
    allowed = {
        "journal": {"issn", "e_issn", "publisher", "frequency", "website"},
        "article": {
            "journal",
            "journal_id",
            "issue",
            "issue_id",
            "volume",
            "issue_number",
            "first_page",
            "last_page",
            "abstract",
            "keywords",
            "authors",
            "peer_review_status",
            "status",
        },
        "report": {
            "series",
            "report_number",
            "issuing_body",
            "period",
            "version",
            "supersedes",
            "workflow_status",
            "status",
        },
    }[name]
    unknown = sorted(set(payload) - allowed)
    if unknown:
        _field_error(name, f"Unknown fields: {', '.join(unknown)}.")
    cleaned = {key: value for key, value in payload.items() if value is not None}
    if name == "report" and "supersedes" in cleaned:
        supersedes = cleaned["supersedes"]
        if isinstance(supersedes, Report):
            cleaned["supersedes"] = supersedes
    if name == "article":
        for key, model in (("journal", Journal), ("issue", Issue)):
            alt = f"{key}_id"
            if alt in cleaned:
                cleaned[key] = cleaned.pop(alt)
            if key in cleaned:
                value = cleaned[key]
                if isinstance(value, model):
                    continue
                if isinstance(value, bool) or not isinstance(value, int | str):
                    _field_error("article", f"Enter a {key} id.")
                raw = str(value)
                if not raw.isdigit():
                    _field_error("article", f"Enter a {key} id.")
                row = model.objects.filter(pk=int(raw)).first()
                if row is None:
                    _field_error("article", f"Unknown {key}.")
                cleaned[key] = row
        for status_field in ("peer_review_status", "status"):
            status_value = cleaned.get(status_field)
            if status_value is not None and status_value not in WorkflowStatus.values:
                _field_error("article", "Choose a valid workflow status.")
    if name == "report":
        for status_field in ("workflow_status", "status"):
            status_value = cleaned.get(status_field)
            if status_value is not None and status_value not in WorkflowStatus.values:
                _field_error("report", "Choose a valid workflow status.")
        if "supersedes" in cleaned:
            value = cleaned["supersedes"]
            if not isinstance(value, Report):
                if isinstance(value, bool) or not isinstance(value, int | str):
                    _field_error("report", "Enter a report id to supersede.")
                raw = str(value)
                if not raw.isdigit():
                    _field_error("report", "Enter a report id to supersede.")
                report_row = Report.objects.filter(pk=int(raw)).first()
                if report_row is None:
                    _field_error("report", "Unknown superseded report.")
                cleaned["supersedes"] = report_row
    return cleaned


def create_resource(data: dict[str, Any], *, actor: Any, request: Any = None) -> Resource:
    """Create a resource, assigning its stable identifier on the server.

    Identifier collisions are retried, and the unique constraint is the final guard.
    """
    payload = dict(data)
    creators = _check_creator_data(payload.pop("creators", None))
    category_values = payload.pop("categories", None)
    materials = _pop_material_data(payload)
    materials = {key: _cleaned_material(key, value) for key, value in materials.items()}

    configured = _resolve_type(payload.get("resource_type", ""))
    is_ebook = payload.get("resource_type", "") == Resource.ResourceType.EBOOK
    if not is_ebook and not payload.get("access_level") and not payload.get("access_scope"):
        payload["access_level"] = (
            configured.default_access_level
            if configured is not None
            else Resource.AccessLevel.PUBLIC
        )
    # E-book metadata defaults and validation (first registration).
    _validate_optional_extended(payload)
    if not payload.get("ownership") and (
        is_ebook
        or (configured is not None and configured.is_digital and not configured.is_physical)
    ):
        payload["ownership"] = Resource.Ownership.LICENSED_DIGITAL
    _validate_ebook_payload(
        payload,
        resource_type=payload.get("resource_type", ""),
        creators=creators,
    )

    category_rows: list[ResourceCategory] = []
    legacy_categories: list[str] = []
    if "category" in payload and payload["category"] not in (None, ""):
        category_row = _resolve_category(payload["category"])
        # A configured custom code is also stored in the legacy field for compatibility.
        if category_row is not None:
            payload["category"] = category_row.code
    else:
        payload["category"] = payload.get("category") or ""

    if category_values is not None:
        category_rows, legacy_categories = _resolve_categories(category_values)
        if category_rows or legacy_categories:
            first = category_rows[0].code if category_rows else legacy_categories[0]
            if not payload.get("category"):
                payload["category"] = first

    if creators and not payload.get("creator"):
        payload["creator"] = creators[0]["name"]

    _validate_material_data(
        Resource(),
        resource_type=payload.get("resource_type", ""),
        journal_data=materials.get("journal"),
        article_data=materials.get("article"),
        report_data=materials.get("report"),
    )

    resource: Resource | None = None
    for _ in range(5):
        try:
            with transaction.atomic():
                resource = Resource.objects.create(
                    identifier=new_resource_identifier(),
                    created_by=actor,
                    updated_by=actor,
                    **payload,
                )
                if category_values is not None:
                    resource.categories.set(category_rows)
                if creators:
                    _create_creators(resource, creators)
                elif resource.creator:
                    ResourceCreator.objects.create(
                        resource=resource, name=resource.creator, role=ResourceCreator.Role.AUTHOR
                    )
                _sync_material(
                    resource,
                    resource_type=resource.resource_type,
                    journal_data=materials.get("journal"),
                    article_data=materials.get("article"),
                    report_data=materials.get("report"),
                )
            break
        except IntegrityError:  # a parallel creation took the identifier; try again
            resource = None
    if resource is None:
        raise ServiceUnavailable()

    _audit("catalogue.resource.created", actor, resource, request)
    if resource.status == Resource.ResourceStatus.PUBLISHED:
        index_resource(resource, actor=actor, request=request)
    return resource


def update_resource(
    resource: Resource, data: dict[str, Any], *, actor: Any, request: Any = None
) -> Resource:
    """Edit a resource's catalogue fields. The identifier never changes."""
    payload = dict(data)
    creators = _check_creator_data(payload.pop("creators")) if "creators" in payload else None
    category_values = payload.pop("categories", None) if "categories" in payload else None
    materials = _pop_material_data(payload)
    materials = {key: _cleaned_material(key, value) for key, value in materials.items()}
    _validate_optional_extended(payload)

    with transaction.atomic():
        locked = Resource.objects.select_for_update().get(pk=resource.pk)
        new_type = payload.get("resource_type", locked.resource_type)
        _resolve_type(new_type, locked)

        # Access scope/acquisition and optional e-book metadata validation, including
        # when an existing non-e-book record is changed into an e-book.
        becoming_ebook = new_type == Resource.ResourceType.EBOOK and (
            locked.resource_type != Resource.ResourceType.EBOOK
        )
        _validate_ebook_payload(
            payload,
            resource_type=new_type,
            current=locked,
            creators_provided=creators is not None,
            creators=creators,
        )
        if becoming_ebook:
            merged = payload
            if not merged.get("creator") and creators:
                merged["creator"] = creators[0]["name"]

        if "category" in payload:
            category_value = payload.get("category")
            if category_value not in (None, ""):
                row = _resolve_category(category_value, locked)
                if row is not None:
                    payload["category"] = row.code
            else:
                payload["category"] = ""

        category_rows: list[ResourceCategory] | None = None
        if category_values is not None:
            category_rows, legacy_categories = _resolve_categories(category_values, locked)
            if not payload.get("category") and "category" not in payload:
                if category_rows:
                    payload["category"] = category_rows[0].code
                elif legacy_categories:
                    payload["category"] = legacy_categories[0]

        _validate_material_data(
            locked,
            resource_type=new_type,
            journal_data=materials.get("journal"),
            article_data=materials.get("article"),
            report_data=materials.get("report"),
        )

        changed: list[str] = []
        for field in EDITABLE_FIELDS:
            if field not in payload:
                continue
            value = payload[field]
            if getattr(locked, field) != value:
                setattr(locked, field, value)
                changed.append(field)
        if creators is not None:
            if creators and not payload.get("creator"):
                locked.creator = creators[0]["name"]
                if "creator" not in changed:
                    changed.append("creator")
            elif not creators and locked.creator:
                locked.creator = ""
                if "creator" not in changed:
                    changed.append("creator")
        # Record the editor even when the request repeated the current values.
        locked.updated_by = actor
        locked.save()

        if category_rows is not None:
            locked.categories.set(category_rows)
            changed.append("categories")
        elif "category" in payload:
            # Keep the legacy primary category represented by an M2M row.
            row = ResourceCategory.objects.filter(code=locked.category).first()
            if row is not None:
                locked.categories.add(row)
        if creators is not None:
            locked.creators.all().delete()
            _create_creators(locked, creators)
            changed.append("creators")
        _sync_material(
            locked,
            resource_type=locked.resource_type,
            journal_data=materials.get("journal"),
            article_data=materials.get("article"),
            report_data=materials.get("report"),
        )

    _audit("catalogue.resource.updated", actor, locked, request, fields=changed)
    if locked.status == Resource.ResourceStatus.PUBLISHED:
        # An approved record is re-indexed after the row is committed. A failure is
        # recorded on the row; it never rolls back this save.
        index_resource(locked, actor=actor, request=request)
    return locked


def submit_for_review(resource: Resource, *, actor: Any, request: Any = None) -> Resource:
    """Move a draft into the review queue without publishing it."""
    with transaction.atomic():
        locked = Resource.objects.select_for_update().get(pk=resource.pk)
        if locked.status == Resource.ResourceStatus.PENDING_REVIEW:
            return locked
        if locked.status == Resource.ResourceStatus.PUBLISHED:
            _field_error("status", "This record is already published.")
        if locked.status == Resource.ResourceStatus.ARCHIVED:
            _field_error("status", "Restore an archived record before submitting it for review.")
        locked.status = Resource.ResourceStatus.PENDING_REVIEW
        locked.updated_by = actor
        locked.save()
    _audit("catalogue.resource.submitted_for_review", actor, locked, request)
    return locked


def archive_resource(resource: Resource, *, actor: Any, request: Any = None) -> Resource:
    """Archive a record and remove it from the public catalogue and search index."""
    with transaction.atomic():
        locked = Resource.objects.select_for_update().get(pk=resource.pk)
        if locked.status == Resource.ResourceStatus.ARCHIVED:
            return locked
        locked.status = Resource.ResourceStatus.ARCHIVED
        locked.updated_by = actor
        locked.save()
    _audit("catalogue.resource.archived", actor, locked, request)
    index_resource(locked, actor=actor, request=request)
    return locked


def restore_resource(resource: Resource, *, actor: Any, request: Any = None) -> Resource:
    """Return an archived record to draft so staff can edit or republish it."""
    with transaction.atomic():
        locked = Resource.objects.select_for_update().get(pk=resource.pk)
        if locked.status != Resource.ResourceStatus.ARCHIVED:
            return locked
        locked.status = Resource.ResourceStatus.DRAFT
        locked.updated_by = actor
        locked.save()
    _audit("catalogue.resource.restored", actor, locked, request)
    return locked


def publish_resource(resource: Resource, *, actor: Any, request: Any = None) -> Resource:
    """Publish a draft or pending-review resource. Idempotent, keeping the identifier."""
    from apps.archive.models import DigitalObject

    with transaction.atomic():
        locked = Resource.objects.select_for_update().get(pk=resource.pk)
        if locked.status == Resource.ResourceStatus.PUBLISHED:
            return locked
        if locked.status == Resource.ResourceStatus.ARCHIVED:
            _field_error("status", "Restore an archived record before publishing.")
        # Never expose an uploaded file that has not been positively scanned clean.
        # Resources without any stored file may still be published.
        unclean = (
            DigitalObject.objects.filter(resource=locked)
            .exclude(object_key="")
            .exclude(scan_status=DigitalObject.ScanStatus.CLEAN)
            .exists()
        )
        if unclean:
            raise ScanRequiredError()
        if locked.resource_type == Resource.ResourceType.EBOOK:
            has_stored_file = (
                DigitalObject.objects.filter(resource=locked).exclude(object_key="").exists()
            )
            if not locked.vendor_url and not has_stored_file:
                _field_error(
                    "vendor_url",
                    "Add a stored file or a vendor URL before publishing an e-book.",
                )
        locked.status = Resource.ResourceStatus.PUBLISHED
        locked.published_at = timezone.now()
        locked.updated_by = actor
        locked.save()

    _audit("catalogue.resource.published", actor, locked, request)
    # Index after the database commit: the row remains authoritative if this fails.
    index_resource(locked, actor=actor, request=request)
    return locked


def reindex_resource(resource: Resource, *, actor: Any, request: Any = None) -> Resource:
    """Retry indexing for a resource after a failed attempt."""
    index_resource(resource, actor=actor, request=request)
    return resource


# ---- Cover image (ILMDAS-55). A record's files are digital objects (apps.archive). ----


def _read_upload(uploaded: UploadedFile, *, max_bytes: int, allowed: dict[str, str], what: str):
    """The upload's bytes and real type (from its first bytes, not its name)."""
    if uploaded.size is None or uploaded.size > max_bytes:
        raise ValidationError(
            {"file": [f"The {what} must be at most {max_bytes // (1024 * 1024)} MB."]}
        )
    body = uploaded.read()
    content_type = detect_mime_type(body)
    if content_type not in allowed:
        kinds = ", ".join(sorted(ext.upper() for ext in allowed.values()))
        raise ValidationError({"file": [f"Upload the {what} as {kinds}."]})
    return body, content_type


def _store(storage: ObjectStorage, key: str, body: bytes, content_type: str) -> None:
    # SEC-09: scan covers with the same ClamAV engine before anything is stored.
    scan_result = scan_object(body, key.rsplit("/", 1)[-1])
    if scan_result["status"] == MalwareScanStatus.INFECTED:
        raise ValidationError({"file": [f"Malware detected: {scan_result['detail']}"]})
    try:
        storage.put_private(key, body, content_type=content_type)
    except ObjectStorageError as exc:
        raise ServiceUnavailable() from exc


def upload_cover(
    resource: Resource,
    uploaded: UploadedFile,
    *,
    actor: Any,
    request: Any = None,
    storage: ObjectStorage | None = None,
) -> Resource:
    """Store a cover image (JPEG, PNG or WebP, up to 2 MB), replacing any earlier one."""
    body, content_type = _read_upload(
        uploaded, max_bytes=MAX_COVER_BYTES, allowed=COVER_TYPES, what="cover image"
    )
    storage = storage or ObjectStorage()
    key = f"catalogue/covers/{resource.identifier}/{uuid.uuid4().hex}.{COVER_TYPES[content_type]}"
    _store(storage, key, body, content_type)
    with transaction.atomic():
        locked = Resource.objects.select_for_update().get(pk=resource.pk)
        previous = locked.cover_object_key
        locked.cover_object_key = key
        locked.cover_mime = content_type
        locked.updated_by = actor
        locked.save()
    storage.delete(previous)
    _audit("catalogue.resource.cover_uploaded", actor, locked, request, content_type=content_type)
    return locked


def remove_cover(
    resource: Resource, *, actor: Any, request: Any = None, storage: ObjectStorage | None = None
) -> Resource:
    with transaction.atomic():
        locked = Resource.objects.select_for_update().get(pk=resource.pk)
        previous = locked.cover_object_key
        if not previous:
            return locked
        locked.cover_object_key = ""
        locked.cover_mime = ""
        locked.updated_by = actor
        locked.save()
    (storage or ObjectStorage()).delete(previous)
    _audit("catalogue.resource.cover_removed", actor, locked, request)
    return locked


def read_cover(resource: Resource, *, storage: ObjectStorage | None = None) -> bytes:
    try:
        return (storage or ObjectStorage()).get_private(resource.cover_object_key)
    except ObjectStorageError as exc:
        raise ServiceUnavailable() from exc
