"""Serializers for catalogue resource records (ILMDAS-37)."""

from __future__ import annotations

from rest_framework import serializers

from .models import Resource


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
    detail_path = serializers.SerializerMethodField()
    thumbnail_path = serializers.SerializerMethodField()

    class Meta:
        model = Resource
        fields = [
            "id",
            "identifier",
            "title",
            "subtitle",
            "creator",
            "resource_type",
            "resource_type_label",
            "edition",
            "publication_date",
            "publisher",
            "place_of_publication",
            "isbn_issn",
            "language",
            "language_label",
            "ownership",
            "ownership_label",
            "category",
            "category_label",
            "access_level",
            "access_level_label",
            "status",
            "status_label",
            "published_at",
            "number_of_pages",
            "physical_format",
            "dimensions",
            "illustrations",
            "accompanying_materials",
            "ddc_classification",
            "ddc_description",
            "abstract_description",
            "notes",
            "keywords",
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
            "detail_path",
            "thumbnail_path",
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
            "detail_path",
            "thumbnail_path",
        ]

    def get_created_by_name(self, obj: Resource) -> str | None:
        return obj.created_by.get_username() if obj.created_by else None

    def get_updated_by_name(self, obj: Resource) -> str | None:
        return obj.updated_by.get_username() if obj.updated_by else None

    def get_detail_path(self, obj: Resource) -> str:
        return f"/catalogue/resources/{obj.id}/"

    def get_thumbnail_path(self, obj: Resource) -> str:
        return ""
