"""Archive API: digital archivists register, upload and manage digital objects.

- Library staff, archivists and administrators may list and view objects, so the
  catalogue record screen can show its linked files (ILMDAS-40).
- Only archivists and administrators register, upload, edit or delete them
  (ILMDAS-56; ``CanUploadArchiveObject``).

``GET objects/?resource=<id>`` lists one record's objects.
``POST objects/<id>/upload/`` stores the file (multipart ``file``, optional ``sha256``).
``GET objects/<id>/content/`` streams it to staff, masters and drafts included.
"""

from __future__ import annotations

from django.http import Http404
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.throttling import UploadRateThrottle
from apps.catalogue.models import Resource
from apps.core.permissions import CanUploadArchiveObject, CanViewObjectDetail

from . import delivery, services
from .models import DigitalObject
from .serializers import DigitalObjectSerializer

READ_ACTIONS = ("list", "retrieve", "content", "metadata")


def _options(choices) -> list[dict[str, str]]:
    return [{"value": value, "label": label} for value, label in choices]


class DigitalObjectViewSet(viewsets.ModelViewSet):
    serializer_class = DigitalObjectSerializer
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        if self.action in READ_ACTIONS:
            return [IsAuthenticated(), CanViewObjectDetail()]
        return [IsAuthenticated(), CanUploadArchiveObject()]

    def get_queryset(self):
        queryset = DigitalObject.objects.select_related("resource")
        resource = self.request.query_params.get("resource")
        if resource:
            if not resource.isdigit():
                raise ValidationError({"resource": ["Give a record id."]})
            queryset = queryset.filter(resource_id=int(resource))
        status = self.request.query_params.get("status")
        if status:
            queryset = queryset.filter(status=status)
        return queryset.order_by("resource_id", "sequence", "id")

    def perform_create(self, serializer):
        data = dict(serializer.validated_data)
        resource: Resource = data.pop("resource")
        serializer.instance = services.register_object(
            resource, data, actor=self.request.user, request=self.request
        )

    def perform_update(self, serializer):
        serializer.instance = services.update_object(
            serializer.instance,
            serializer.validated_data,
            actor=self.request.user,
            request=self.request,
        )

    def perform_destroy(self, instance):
        services.delete_object(instance, actor=self.request.user, request=self.request)

    @action(
        detail=True,
        methods=["post"],
        url_path="upload",
        parser_classes=[MultiPartParser, FormParser],
        throttle_classes=[UploadRateThrottle],
    )
    def upload(self, request, pk=None):
        """Store or replace the object's file (ILMDAS-57)."""
        uploaded = request.FILES.get("file")
        if uploaded is None:
            raise ValidationError({"file": ["Attach a file."]})
        obj = services.upload_file(
            self.get_object(),
            uploaded,
            expected_sha256=request.data.get("sha256", ""),
            actor=request.user,
            request=request,
        )
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["get"], url_path="content")
    def content(self, request, pk=None):
        """The stored file for staff review, in byte ranges like the public player."""
        obj = self.get_object()
        if not obj.has_file:
            raise Http404
        return delivery.stream_response(
            obj, request.headers.get("Range", ""), head=request.method == "HEAD"
        )

    @action(detail=False, methods=["get"], url_path="metadata")
    def metadata(self, request):
        """Form options, so the workspace uses the same vocabulary as the API."""
        return Response(
            {
                "kinds": _options(DigitalObject.Kind.choices),
                "roles": _options(DigitalObject.Role.choices),
                "statuses": _options(DigitalObject.Status.choices),
                "access_levels": _options(Resource.AccessLevel.choices),
                "max_bytes": {kind: services.max_bytes(kind) for kind in DigitalObject.Kind.values},
            }
        )
