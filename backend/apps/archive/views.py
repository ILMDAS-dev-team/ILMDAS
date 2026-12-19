"""Archive API: digital archivists register, upload and manage digital objects.

- Library staff, archivists and administrators may list and view objects, so the
  catalogue record screen can show its linked files (ILMDAS-40).
- Only archivists and administrators register, upload, edit or delete them
  (ILMDAS-56; ``CanUploadArchiveObject``).

``GET objects/?resource=<id>`` lists one record's objects.
``POST objects/<id>/upload/`` ClamAV-scans and stores the file (multipart ``file``,
optional ``sha256``).
``GET objects/<id>/content/`` streams it to staff, masters and drafts included.
``POST objects/<id>/rescan/`` rescans the stored file with the configured engine.
``POST objects/<id>/transcript/`` saves the text for review; ``approve/`` puts it in
search (ILMDAS-60); ``fixity/`` checks the stored file against its checksum.

The list also takes ``q`` (record title or identifier, object identifier), ``kind``,
``ocr_status`` and ``fixity`` (ok, mismatch or unchecked), for the Archive workspace;
without ``resource`` the list is paged (``page``).
"""

from __future__ import annotations

from django.db.models import Q
from django.http import Http404
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.throttling import UploadRateThrottle
from apps.catalogue.models import Resource
from apps.core.pagination import NumberedPagination
from apps.core.permissions import CanUploadArchiveObject, CanViewObjectDetail

from . import delivery, services
from .models import DigitalObject
from .serializers import DigitalObjectSerializer

READ_ACTIONS = ("list", "retrieve", "content", "metadata")

FIXITY_FILTERS = {
    "ok": {"fixity_ok": True},
    "mismatch": {"fixity_ok": False},
    "unchecked": {"fixity_ok__isnull": True},
}


def _options(choices) -> list[dict[str, str]]:
    return [{"value": value, "label": label} for value, label in choices]


class WorkspacePagination(NumberedPagination):
    page_size = 25


class DigitalObjectViewSet(viewsets.ModelViewSet):
    serializer_class = DigitalObjectSerializer
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        if self.action in READ_ACTIONS:
            return [IsAuthenticated(), CanViewObjectDetail()]
        return [IsAuthenticated(), CanUploadArchiveObject()]

    @property
    def paginator(self):
        """One record's files come as a plain list; the workspace list is paged."""
        if self.request.query_params.get("resource"):
            return None
        if not hasattr(self, "_paginator"):
            self._paginator = WorkspacePagination()
        return self._paginator

    def get_queryset(self):
        queryset = DigitalObject.objects.select_related("resource", "ocr_reviewed_by")
        resource = self.request.query_params.get("resource")
        if resource:
            if not resource.isdigit():
                raise ValidationError({"resource": ["Give a record id."]})
            queryset = queryset.filter(resource_id=int(resource))
        params = self.request.query_params
        for field in ("status", "kind", "ocr_status"):
            if params.get(field):
                queryset = queryset.filter(**{field: params[field]})
        fixity = params.get("fixity")
        if fixity:
            if fixity not in FIXITY_FILTERS:
                raise ValidationError({"fixity": ["Use ok, mismatch or unchecked."]})
            queryset = queryset.filter(**FIXITY_FILTERS[fixity])
        text = params.get("q", "").strip()
        if text:
            queryset = queryset.filter(
                Q(identifier__icontains=text)
                | Q(resource__title__icontains=text)
                | Q(resource__identifier__icontains=text)
            )
        if resource:
            return queryset.order_by("sequence", "id")
        # The workspace shows the newest work first.
        return queryset.order_by("-updated_at", "-id")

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

    @action(
        detail=True,
        methods=["post"],
        url_path="rescan",
        throttle_classes=[UploadRateThrottle],
    )
    def rescan(self, request, pk=None):
        """Re-run the ClamAV scan on the stored file, e.g. after the engine recovers."""
        obj = services.rescan_object(self.get_object(), actor=request.user, request=request)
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

    @action(detail=True, methods=["post"], url_path="transcript")
    def transcript(self, request, pk=None):
        """Save the typed or corrected text; it waits for review (ILMDAS-60)."""
        text = request.data.get("transcript")
        if not isinstance(text, str):
            raise ValidationError({"transcript": ["Give the text."]})
        obj = services.save_transcript(self.get_object(), text, actor=request.user, request=request)
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"], url_path="approve")
    def approve(self, request, pk=None):
        """Approve the text for search (ILMDAS-60, ILMDAS-242)."""
        obj = services.approve_transcript(self.get_object(), actor=request.user, request=request)
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"], url_path="fixity")
    def fixity(self, request, pk=None):
        """Recompute the stored file's SHA-256 and compare it with the recorded one."""
        obj = services.check_fixity(self.get_object(), actor=request.user, request=request)
        return Response(self.get_serializer(obj).data)

    @action(detail=False, methods=["get"], url_path="metadata")
    def metadata(self, request):
        """Form options, so the workspace uses the same vocabulary as the API."""
        return Response(
            {
                "kinds": _options(DigitalObject.Kind.choices),
                "roles": _options(DigitalObject.Role.choices),
                "statuses": _options(DigitalObject.Status.choices),
                "ocr_statuses": _options(DigitalObject.OcrStatus.choices),
                "access_levels": _options(Resource.AccessLevel.choices),
                "max_bytes": {kind: services.max_bytes(kind) for kind in DigitalObject.Kind.values},
            }
        )
