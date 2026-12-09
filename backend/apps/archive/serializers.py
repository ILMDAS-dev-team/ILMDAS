"""Serializers for digital objects (ILMDAS-56, ILMDAS-57)."""

from __future__ import annotations

from rest_framework import serializers

from apps.catalogue.models import Resource

from .models import DigitalObject


class DigitalObjectSerializer(serializers.ModelSerializer):
    """Staff view of an object. The file fields are set by the upload, never by the client."""

    resource = serializers.PrimaryKeyRelatedField(queryset=Resource.objects.all())
    resource_identifier = serializers.CharField(source="resource.identifier", read_only=True)
    resource_title = serializers.CharField(source="resource.title", read_only=True)
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    effective_access_level = serializers.CharField(read_only=True)
    is_deliverable = serializers.BooleanField(read_only=True)
    ocr_status_label = serializers.CharField(source="get_ocr_status_display", read_only=True)
    ocr_reviewed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = DigitalObject
        fields = [
            "id",
            "identifier",
            "resource",
            "resource_identifier",
            "resource_title",
            "kind",
            "kind_label",
            "role",
            "role_label",
            "label",
            "sequence",
            "status",
            "status_label",
            "failure_reason",
            "file_name",
            "mime",
            "size",
            "sha256",
            "uploaded_at",
            "duration_seconds",
            "pages",
            "width",
            "height",
            "access_level",
            "effective_access_level",
            "watermark_required",
            "ocr_status",
            "ocr_status_label",
            "transcript",
            "ocr_reviewed_at",
            "ocr_reviewed_by_name",
            "rights_statement",
            "attribution",
            "source_url",
            "fixity_checked_at",
            "fixity_ok",
            "is_deliverable",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "identifier",
            "status",
            "failure_reason",
            "file_name",
            "mime",
            "size",
            "sha256",
            "uploaded_at",
            "duration_seconds",
            "pages",
            "width",
            "height",
            "ocr_status",
            "transcript",
            "ocr_reviewed_at",
            "fixity_checked_at",
            "fixity_ok",
            "created_at",
            "updated_at",
        ]

    def get_ocr_reviewed_by_name(self, obj: DigitalObject) -> str:
        reviewer = obj.ocr_reviewed_by
        if reviewer is None:
            return ""
        return reviewer.get_full_name() or reviewer.get_username()

    def validate(self, attrs):
        # The record and the kind are fixed once registered: register a new object instead.
        if self.instance is not None:
            for field in ("resource", "kind"):
                if field in attrs and attrs[field] != getattr(self.instance, field):
                    raise serializers.ValidationError(
                        {field: ["This can't be changed. Register a new object instead."]}
                    )
        return attrs


class PublicMediaSerializer(serializers.ModelSerializer):
    """A deliverable file as the public catalogue shows it: no storage details.

    The approved transcript is added by the catalogue only for readers who may open
    the object (ILMDAS-180).
    """

    class Meta:
        model = DigitalObject
        fields = [
            "id",
            "kind",
            "label",
            "mime",
            "size",
            "duration_seconds",
            "pages",
            "watermark_required",
            "rights_statement",
            "attribution",
            "source_url",
        ]
        read_only_fields = fields
