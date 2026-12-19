"""Serializers for catalogue resource records (ILMDAS-37)."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.archive.models import DigitalObject, deliverable
from apps.archive.serializers import PublicMediaSerializer

# Imported by name: these serializers have a field called "access".
from .access import AccessDecision, access_payload, decide
from .models import (
    Resource,
    ResourceCategory,
    ResourceType,
)
from .public import FORMATS, format_of
from .taxonomy import known_category_codes, known_resource_type_codes

VALID_FORMAT_CODES = ("pdf", "epub", "image", "audio", "video")


class ResourceTypeSerializer(serializers.ModelSerializer):
    """An administrator-managed resource type. ``code`` is fixed once created."""

    class Meta:
        model = ResourceType
        fields = [
            "id",
            "code",
            "name",
            "is_physical",
            "is_digital",
            "allowed_formats",
            "default_access_level",
            "active",
            "sort_order",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_code(self, value: str) -> str:
        if self.instance is not None and value != self.instance.code:
            raise serializers.ValidationError("A resource type's code can't be changed.")
        return value

    def validate_allowed_formats(self, value):
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise serializers.ValidationError("Enter a list of format codes.")
        cleaned = []
        for item in value:
            code = item.strip().lower()
            if code not in VALID_FORMAT_CODES:
                raise serializers.ValidationError(
                    f"Unknown format: {item}. Use {', '.join(VALID_FORMAT_CODES)}."
                )
            if code not in cleaned:
                cleaned.append(code)
        return cleaned

    def validate_default_access_level(self, value: str) -> str:
        if value not in Resource.AccessLevel.values:
            raise serializers.ValidationError("Choose a valid default access level.")
        return value

    def validate(self, attrs: dict) -> dict:
        is_physical = attrs.get(
            "is_physical", self.instance.is_physical if self.instance is not None else False
        )
        is_digital = attrs.get(
            "is_digital", self.instance.is_digital if self.instance is not None else True
        )
        if not (is_physical or is_digital):
            raise serializers.ValidationError(
                {"is_physical": ["A resource type must be physical, digital, or both."]}
            )
        return attrs


class ResourceCategorySerializer(serializers.ModelSerializer):
    """A configurable catalogue category/subject. ``code`` is fixed once created."""

    class Meta:
        model = ResourceCategory
        fields = [
            "id",
            "code",
            "name",
            "ddc_reference",
            "parent",
            "active",
            "sort_order",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_code(self, value: str) -> str:
        if self.instance is not None and value != self.instance.code:
            raise serializers.ValidationError("A category's code can't be changed.")
        return value

    def validate_parent(self, value):
        if value is None or self.instance is None:
            return value
        seen = set()
        current = value
        while current is not None and current.pk not in seen:
            if current.pk == self.instance.pk:
                raise serializers.ValidationError("A category cannot be under itself.")
            seen.add(current.pk)
            current = current.parent
        return value


class ResourceSerializer(serializers.ModelSerializer):
    """Create, view and edit a resource. The identifier is server-owned and read-only."""

    resource_type = serializers.CharField(max_length=64)
    uuid = serializers.UUIDField(read_only=True)
    resource_type_label = serializers.SerializerMethodField()
    language_label = serializers.CharField(source="get_language_display", read_only=True)
    ownership_label = serializers.CharField(source="get_ownership_display", read_only=True)
    category = serializers.CharField(required=False, allow_blank=True, max_length=64)
    # The service layer normalises aliases such as "PDF/A" to a stored code.
    file_format = serializers.CharField(required=False, allow_blank=True, max_length=32)
    acquisition_cost = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, allow_null=True
    )
    category_label = serializers.SerializerMethodField()
    access_level_label = serializers.CharField(source="get_access_level_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    index_status_label = serializers.CharField(source="get_index_status_display", read_only=True)
    created_by_name = serializers.SerializerMethodField()
    updated_by_name = serializers.SerializerMethodField()
    has_cover = serializers.BooleanField(read_only=True)
    has_file = serializers.BooleanField(read_only=True)
    categories = serializers.SerializerMethodField()
    creators = serializers.SerializerMethodField()
    journal = serializers.SerializerMethodField()
    article = serializers.SerializerMethodField()
    report = serializers.SerializerMethodField()
    access_scope_label = serializers.CharField(source="get_access_scope_display", read_only=True)
    carrier_label = serializers.CharField(source="get_carrier_display", read_only=True)
    acquisition_model_label = serializers.CharField(
        source="get_acquisition_model_display", read_only=True
    )
    file_format_label = serializers.CharField(source="get_file_format_display", read_only=True)
    wcag_level_label = serializers.CharField(source="get_wcag_level_display", read_only=True)
    # System-generated file metadata from the primary digital object (read-only).
    file_name = serializers.SerializerMethodField()
    file_mime = serializers.SerializerMethodField()
    file_size = serializers.SerializerMethodField()
    file_sha256 = serializers.SerializerMethodField()
    pages = serializers.SerializerMethodField()
    reflowable = serializers.SerializerMethodField()
    scan_status = serializers.SerializerMethodField()
    scan_status_label = serializers.SerializerMethodField()
    ocr_status = serializers.SerializerMethodField()
    fulltext_index_status = serializers.SerializerMethodField()
    storage_object_key = serializers.SerializerMethodField()

    class Meta:
        model = Resource
        fields = [
            "id",
            "identifier",
            "uuid",
            "title",
            "subtitle",
            "creator",
            "resource_type",
            "resource_type_label",
            "publication_date",
            "original_calendar_label",
            "language",
            "language_label",
            "ownership",
            "ownership_label",
            "category",
            "category_label",
            "categories",
            "creators",
            "access_level",
            "access_level_label",
            "access_scope",
            "access_scope_label",
            "description",
            "has_cover",
            "has_file",
            "carrier",
            "carrier_label",
            "publisher",
            "publication_year",
            "acquisition_model",
            "acquisition_model_label",
            "vendor_url",
            "file_format",
            "file_format_label",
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
            "wcag_level_label",
            "cover_image_reference",
            "accession_number",
            "collection",
            "acquisition_source",
            "acquisition_cost",
            "file_name",
            "file_mime",
            "file_size",
            "file_sha256",
            "pages",
            "reflowable",
            "scan_status",
            "scan_status_label",
            "ocr_status",
            "fulltext_index_status",
            "storage_object_key",
            "journal",
            "article",
            "report",
            "status",
            "status_label",
            "published_at",
            "index_status",
            "index_status_label",
            "index_error",
            "indexed_at",
            "last_index_attempt_at",
            "created_by",
            "created_by_name",
            "updated_by",
            "updated_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "identifier",
            "uuid",
            "resource_type_label",
            "language_label",
            "ownership_label",
            "category_label",
            "categories",
            "creators",
            "access_level_label",
            "access_scope_label",
            "carrier_label",
            "acquisition_model_label",
            "file_format_label",
            "wcag_level_label",
            "file_name",
            "file_mime",
            "file_size",
            "file_sha256",
            "pages",
            "reflowable",
            "scan_status",
            "scan_status_label",
            "ocr_status",
            "fulltext_index_status",
            "storage_object_key",
            "journal",
            "article",
            "report",
            "status",
            "status_label",
            "published_at",
            "index_status",
            "index_status_label",
            "index_error",
            "indexed_at",
            "last_index_attempt_at",
            "created_by",
            "created_by_name",
            "updated_by",
            "updated_by_name",
            "created_at",
            "updated_at",
        ]

    def to_internal_value(self, data):
        """Keep the fields the service layer validates (creators, categories, materials)."""
        raw = data.dict() if hasattr(data, "dict") else dict(data)
        # Empty optional inputs mean "not set".
        for key in ("embargo_start_date", "subscription_expiry_date", "acquisition_cost"):
            if raw.get(key) == "":
                raw[key] = None
        extra = {}
        for key in ("creators", "categories", "journal", "article", "report"):
            if key in raw:
                extra[key] = raw.pop(key)
        self._nested_extra = extra
        validated = super().to_internal_value(raw)
        validated.update(extra)
        return validated

    def get_resource_type_label(self, obj: Resource) -> str:
        row = getattr(obj, "resource_type_ref", None)
        if row is not None:
            return row.name
        return obj.get_resource_type_display()

    def get_category_label(self, obj: Resource) -> str:
        if obj.pk:
            for row in obj.categories.all():
                if row.code == obj.category:
                    return row.name
        return obj.get_category_display()

    def get_categories(self, obj: Resource) -> list[str]:
        if obj.pk is None:
            return []
        return list(obj.subject_codes)

    def get_creators(self, obj: Resource) -> list[dict[str, object]]:
        if obj.pk is None:
            return []
        return [
            {
                "id": row.pk,
                "name": row.name,
                "role": row.role,
                "role_label": row.get_role_display(),
                "affiliation": row.affiliation,
                "authority_record": row.authority_record_id,
                "authority_record_name": (
                    row.authority_record.name
                    if row.authority_record_id and row.authority_record is not None
                    else ""
                ),
                "sort_order": row.sort_order,
            }
            for row in obj.creators.all()
        ]

    def _material_dict(self, obj, attr: str, fields: tuple[str, ...]):
        if obj.pk is None:
            return None
        instance = getattr(obj, attr, None)
        if instance is None:
            return None
        return {
            field: getattr(instance, f"{field}_id")
            if field in ("journal", "issue", "supersedes")
            else getattr(instance, field)
            for field in fields
        }

    def get_journal(self, obj: Resource):
        return self._material_dict(
            obj,
            "journal",
            ("id", "status", "issn", "e_issn", "publisher", "frequency", "website"),
        )

    def get_article(self, obj: Resource):
        return self._material_dict(
            obj,
            "article",
            (
                "id",
                "journal",
                "issue",
                "volume",
                "issue_number",
                "first_page",
                "last_page",
                "abstract",
                "keywords",
                "authors",
                "status",
                "peer_review_status",
                "submitted_at",
                "approved_at",
                "published_at",
                "withdrawn_at",
            ),
        )

    def get_report(self, obj: Resource):
        return self._material_dict(
            obj,
            "report",
            (
                "id",
                "series",
                "report_number",
                "issuing_body",
                "period",
                "version",
                "supersedes",
                "status",
                "workflow_status",
                "submitted_at",
                "approved_at",
                "published_at",
                "withdrawn_at",
            ),
        )

    def get_created_by_name(self, obj: Resource) -> str | None:
        return obj.created_by.get_username() if obj.created_by else None

    def get_updated_by_name(self, obj: Resource) -> str | None:
        return obj.updated_by.get_username() if obj.updated_by else None

    @staticmethod
    def _primary_object(obj: Resource) -> DigitalObject | None:
        if obj.pk is None:
            return None
        # Prefer a complete access copy, then any stored object, then any object.
        objects = list(obj.digital_objects.all())
        for item in objects:
            if item.is_deliverable:
                return item
        for item in objects:
            if item.object_key:
                return item
        return objects[0] if objects else None

    def _object_field(self, obj: Resource, field: str):
        item = self._primary_object(obj)
        return getattr(item, field) if item is not None else None

    def get_file_name(self, obj: Resource) -> str:
        return self._object_field(obj, "file_name") or ""

    def get_file_mime(self, obj: Resource) -> str:
        return self._object_field(obj, "mime") or ""

    def get_file_size(self, obj: Resource) -> int | None:
        item = self._primary_object(obj)
        return item.size if item is not None and item.object_key else None

    def get_file_sha256(self, obj: Resource) -> str:
        return self._object_field(obj, "sha256") or ""

    def get_pages(self, obj: Resource) -> int | None:
        return self._object_field(obj, "pages")

    def get_reflowable(self, obj: Resource) -> bool | None:
        item = self._primary_object(obj)
        if item is None:
            # EPUB by default is reflowable; an e-book with no file yet has no flag.
            return None
        return item.reflowable

    def get_scan_status(self, obj: Resource) -> str:
        return self._object_field(obj, "scan_status") or ""

    def get_scan_status_label(self, obj: Resource) -> str:
        return self._object_field(obj, "scan_label") or ""

    def get_ocr_status(self, obj: Resource) -> str:
        return self._object_field(obj, "ocr_status") or ""

    def get_fulltext_index_status(self, obj: Resource) -> str:
        item = self._primary_object(obj)
        if item is None:
            return "none"
        if item.ocr_status == DigitalObject.OcrStatus.PENDING:
            return "pending"
        if item.ocr_status == DigitalObject.OcrStatus.APPROVED:
            if obj.status == Resource.ResourceStatus.PUBLISHED and (
                obj.index_status == Resource.IndexStatus.INDEXED
            ):
                return "indexed"
            return "pending"
        return "none"

    def get_storage_object_key(self, obj: Resource) -> str:
        return self._object_field(obj, "object_key") or ""


# ---- Public catalogue (ILMDAS-41) ----


class CatalogueQuerySerializer(serializers.Serializer):
    """The filters a public catalogue list accepts. Unknown values answer 400."""

    format = serializers.ChoiceField(choices=FORMATS, default="all")
    q = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    category = serializers.CharField(required=False, allow_blank=True, default="")
    type = serializers.CharField(required=False, allow_blank=True, default="")
    physical = serializers.CharField(required=False, allow_blank=True, default="")
    digital = serializers.CharField(required=False, allow_blank=True, default="")
    language = serializers.ChoiceField(
        choices=Resource.Language.choices, required=False, allow_blank=True, default=""
    )
    # "member" also matches restricted items: both need a plan.
    access = serializers.ChoiceField(
        choices=["public", "member"], required=False, allow_blank=True, default=""
    )
    sort = serializers.ChoiceField(choices=["recent", "title"], default="recent")
    page = serializers.IntegerField(min_value=1, default=1)

    def validate_category(self, value: str) -> str:
        if value and value not in known_category_codes():
            raise serializers.ValidationError("Choose a configured category.")
        return value

    def validate_type(self, value: str) -> str:
        if value and value not in known_resource_type_codes():
            raise serializers.ValidationError("Choose a configured resource type.")
        return value

    def validate_physical(self, value: str) -> str:
        if value not in ("", "0", "1", "true", "false", "yes", "no"):
            raise serializers.ValidationError("Use true or false.")
        return value

    def validate_digital(self, value: str) -> str:
        if value not in ("", "0", "1", "true", "false", "yes", "no"):
            raise serializers.ValidationError("Use true or false.")
        return value


class PublicItemSerializer(serializers.ModelSerializer):
    """A catalogue record as anyone may see it: public fields only.

    Needs ``reader`` (an ``access.ReaderContext``) in the serializer context, so access
    is worked out without a membership lookup per item.
    """

    format = serializers.SerializerMethodField()
    publication_year = serializers.SerializerMethodField()
    has_file = serializers.SerializerMethodField()
    has_cover = serializers.SerializerMethodField()
    access = serializers.SerializerMethodField()

    class Meta:
        model = Resource
        fields = [
            "id",
            "identifier",
            "title",
            "creator",
            "resource_type",
            "format",
            "publication_date",
            "publication_year",
            "language",
            "category",
            "access_level",
            "published_at",
            "has_file",
            "has_cover",
            "access",
        ]
        read_only_fields = fields

    def get_format(self, obj: Resource) -> str | None:
        return format_of(obj.resource_type)

    def get_publication_year(self, obj: Resource) -> str:
        if obj.publication_year is not None:
            return str(obj.publication_year)
        return obj.publication_date[:4]

    def get_has_file(self, obj: Resource) -> bool:
        """Whether the record has a file to read, watch, listen to or view."""
        return obj.has_file

    def get_has_cover(self, obj: Resource) -> bool:
        return obj.has_cover

    def _decision(self, obj: Resource) -> AccessDecision:
        return decide(self.context["reader"], obj)

    def get_access(self, obj: Resource) -> dict[str, Any]:
        decision = self._decision(obj)
        return {"can_read": decision.allowed, "reason": decision.reason}


class PublicItemDetailSerializer(PublicItemSerializer):
    """One record, with its description, the full access answer (plans that open it),
    its playable files and its physical copies.
    """

    media = serializers.SerializerMethodField()
    copies = serializers.SerializerMethodField()

    class Meta(PublicItemSerializer.Meta):
        fields = [
            *PublicItemSerializer.Meta.fields,
            "description",
            "subtitle",
            "publisher",
            "place_of_publication",
            "series_name",
            "series_volume",
            "tags",
            "target_audience",
            "reading_level",
            "acquisition_model",
            "access_scope",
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
            "screen_reader_ready",
            "has_alt_text",
            "tagged_pdf",
            "wcag_level",
            "media",
            "copies",
        ]
        read_only_fields = fields

    def get_access(self, obj: Resource) -> dict[str, Any]:
        return access_payload(obj, self._decision(obj))

    def get_media(self, obj: Resource) -> list[dict[str, Any]]:
        """Complete access copies only; masters and unfinished uploads are never listed.

        Each says whether this reader may open it: an object may be stricter than its
        record (ILMDAS-61).
        """
        reader = self.context["reader"]
        items = []
        for media in deliverable(obj.digital_objects.all()):
            data = PublicMediaSerializer(media).data
            data["can_open"] = decide(reader, obj, media.access_level or None).allowed
            approved = media.ocr_status == DigitalObject.OcrStatus.APPROVED
            data["transcript"] = media.transcript if approved and data["can_open"] else ""
            items.append(data)
        return items

    def get_copies(self, obj: Resource) -> list[dict[str, Any]]:
        """Physical copies. The shelf location is only for readers allowed to see the
        record's content (ILMDAS-154); everyone sees whether a copy is available.
        """
        show_location = self._decision(obj).allowed
        return [
            {
                "call_number": copy.call_number,
                "location": copy.location if show_location else "",
                "status": copy.status,
                "status_label": copy.get_status_display(),
                "loanable": copy.loanable,
            }
            for copy in obj.copies.all()
        ]
