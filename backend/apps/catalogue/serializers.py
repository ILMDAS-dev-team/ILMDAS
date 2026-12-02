"""Serializers for catalogue resource records (ILMDAS-37)."""

from __future__ import annotations

from rest_framework import serializers

from .models import Resource


class ResourceSerializer(serializers.ModelSerializer):
    """Create, view and edit a resource. The identifier is server-owned and read-only."""

    resource_type_label = serializers.CharField(source="get_resource_type_display", read_only=True)
    access_level_label = serializers.CharField(source="get_access_level_display", read_only=True)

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
            "ownership",
            "category",
            "access_level",
            "access_level_label",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "identifier",
            "resource_type_label",
            "access_level_label",
            "created_by",
            "created_at",
            "updated_at",
        ]
