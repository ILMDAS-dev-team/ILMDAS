"""Serializers for catalogue resource records (ILMDAS-37)."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.archive.models import DigitalObject, deliverable
from apps.archive.serializers import PublicMediaSerializer

# Imported by name: these serializers have a field called "access".
from .access import AccessDecision, access_payload, decide
from .models import Resource
from .public import FORMATS, format_of


class ResourceSerializer(serializers.ModelSerializer):
    """Create, view and edit a resource. The identifier is server-owned and read-only."""

    resource_type_label = serializers.CharField(source="get_resource_type_display", read_only=True)
    language_label = serializers.CharField(source="get_language_display", read_only=True)
    ownership_label = serializers.CharField(source="get_ownership_display", read_only=True)
    category_label = serializers.CharField(source="get_category_display", read_only=True)
    access_level_label = serializers.CharField(source="get_access_level_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    index_status_label = serializers.CharField(source="get_index_status_display", read_only=True)
    created_by_name = serializers.SerializerMethodField()
    updated_by_name = serializers.SerializerMethodField()
    has_cover = serializers.BooleanField(read_only=True)
    has_file = serializers.BooleanField(read_only=True)

    class Meta:
        model = Resource
        fields = [
            "id",
            "identifier",
            "title",
            "creator",
            "resource_type",
            "resource_type_label",
            "publication_date",
            "language",
            "language_label",
            "ownership",
            "ownership_label",
            "category",
            "category_label",
            "access_level",
            "access_level_label",
            "description",
            "has_cover",
            "has_file",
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
            "resource_type_label",
            "language_label",
            "ownership_label",
            "category_label",
            "access_level_label",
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

    def get_created_by_name(self, obj: Resource) -> str | None:
        return obj.created_by.get_username() if obj.created_by else None

    def get_updated_by_name(self, obj: Resource) -> str | None:
        return obj.updated_by.get_username() if obj.updated_by else None


# ---- Public catalogue (ILMDAS-41) ----


class CatalogueQuerySerializer(serializers.Serializer):
    """The filters a public catalogue list accepts. Unknown values answer 400."""

    format = serializers.ChoiceField(choices=FORMATS, default="all")
    q = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    category = serializers.ChoiceField(
        choices=Resource.Category.choices, required=False, allow_blank=True, default=""
    )
    language = serializers.ChoiceField(
        choices=Resource.Language.choices, required=False, allow_blank=True, default=""
    )
    # "member" also matches restricted items: both need a plan.
    access = serializers.ChoiceField(
        choices=["public", "member"], required=False, allow_blank=True, default=""
    )
    sort = serializers.ChoiceField(choices=["recent", "title"], default="recent")
    page = serializers.IntegerField(min_value=1, default=1)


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
        fields = [*PublicItemSerializer.Meta.fields, "description", "media", "copies"]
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
