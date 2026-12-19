"""Catalogue API: staff create, view, edit and publish resource records (ILMDAS-37).

E-books are the current focus; catalogue fields will be customised later.
Covers FR-CAT-001, FR-CAT-002, FR-CAT-003 and UC-01.
"""

from __future__ import annotations

from django.db.models import Count, F, Q
from django.db.models.functions import Lower
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotAuthenticated, PermissionDenied, ValidationError
from rest_framework.negotiation import DefaultContentNegotiation
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.constants import ROLE_SYSTEM_ADMINISTRATOR
from apps.accounts.permissions import HasRole
from apps.accounts.throttling import UploadRateThrottle
from apps.archive import delivery
from apps.archive.models import DigitalObject, deliverable
from apps.audit.models import AuditOutcome, record_audit_event
from apps.core.pagination import NumberedPagination

from . import access, services
from .constants import CATALOGUE_MANAGER_ROLES
from .models import Resource, ResourceCategory, ResourceCreator, ResourceType
from .public import FORMATS, format_of, public_queryset, with_has_media
from .serializers import (
    CatalogueQuerySerializer,
    PublicItemDetailSerializer,
    PublicItemSerializer,
    ResourceCategorySerializer,
    ResourceSerializer,
    ResourceTypeSerializer,
)
from .taxonomy import category_options, resource_type_options
from .throttling import CATALOGUE_THROTTLES, MEDIA_THROTTLES


def _options(choices) -> list[dict[str, str]]:
    return [{"value": value, "label": label} for value, label in choices]


def _uploaded(request):
    uploaded = request.FILES.get("file")
    if uploaded is None:
        raise ValidationError({"file": ["Attach a file."]})
    return uploaded


def _cover_response(resource: Resource, *, cache: str) -> HttpResponse:
    if not resource.has_cover:
        raise Http404
    response = HttpResponse(services.read_cover(resource), content_type=resource.cover_mime)
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = cache
    return response


class CataloguePagination(NumberedPagination):
    """24 a page: the full-width grid shows 4–6 cards a row."""

    page_size = 24


class _TaxonomyViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Reference values that are edited and retired, never deleted."""

    permission_classes = [IsAuthenticated, HasRole]
    audit_object_type = ""
    audit_prefix = ""
    http_method_names = ["get", "post", "patch", "put", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.query_params.get("active") in ("1", "true"):
            queryset = queryset.filter(active=True)
        return queryset

    def _audit(self, action: str, value, **details) -> None:
        record_audit_event(
            action=f"{self.audit_prefix}.{action}",
            actor=self.request.user,
            object_type=self.audit_object_type,
            object_id=str(value.pk),
            details={"code": value.code, "name": value.name, **details},
            request=self.request,
        )

    def perform_create(self, serializer):
        self._audit("created", serializer.save())

    def perform_update(self, serializer):
        instance = serializer.instance
        was_active = instance.active
        changed = sorted(
            field
            for field, value in serializer.validated_data.items()
            if getattr(instance, field) != value
        )
        value = serializer.save()
        if changed:
            self._audit("updated", value, fields=changed)
        if was_active and not value.active:
            self._audit("retired", value)


class ResourceTypeManageViewSet(_TaxonomyViewSet):
    """Administrator-only resource type catalogue (Task B)."""

    queryset = ResourceType.objects.all()
    serializer_class = ResourceTypeSerializer
    required_roles = (ROLE_SYSTEM_ADMINISTRATOR,)
    audit_object_type = "ResourceType"
    audit_prefix = "catalogue.type"


class ResourceCategoryManageViewSet(_TaxonomyViewSet):
    """Catalogue staff manage the subject/category vocabulary."""

    queryset = ResourceCategory.objects.select_related("parent").all()
    serializer_class = ResourceCategorySerializer
    required_roles = CATALOGUE_MANAGER_ROLES
    audit_object_type = "ResourceCategory"
    audit_prefix = "catalogue.category"


class PublicOptionsView(APIView):
    """Configured public catalogue options and facet vocabularies."""

    permission_classes = [AllowAny]
    throttle_classes = CATALOGUE_THROTTLES

    def get(self, request):
        types = resource_type_options(active_only=True)
        categories = category_options(active_only=True)
        return Response(
            {
                "resource_types": types,
                "types": types,
                "categories": categories,
                "languages": _options(Resource.Language.choices),
                "access_levels": _options(Resource.AccessLevel.choices),
                "carriers": _options(Resource.Carrier.choices),
                "acquisition_models": _options(Resource.AcquisitionModel.choices),
                "access_scopes": _options(Resource.AccessScope.choices),
                "file_formats": _options(Resource.FileFormat.choices),
                "wcag_levels": _options(Resource.WcagLevel.choices),
                "formats": [
                    {"value": "all", "label": "All items"},
                    {"value": "books", "label": "Books"},
                    {"value": "journals", "label": "Journals"},
                    {"value": "video", "label": "Video"},
                    {"value": "audio", "label": "Audio"},
                    {"value": "archives", "label": "Archives"},
                ],
                "facets": {
                    "physical": [row for row in types if row["is_physical"]],
                    "digital": [row for row in types if row["is_digital"]],
                    "types": types,
                    "categories": categories,
                },
                "physical": [row for row in types if row["is_physical"]],
                "digital": [row for row in types if row["is_digital"]],
            }
        )


class ResourceViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Authorized library and archive staff create, view, edit and publish resources.

    The stable identifier is generated by the server and is never accepted from the
    client. Resources are edited, not deleted, so an identifier is never reused.
    """

    queryset = with_has_media(
        Resource.objects.select_related(
            "created_by", "updated_by", "resource_type_ref"
        ).prefetch_related(
            "categories",
            "creators__authority_record",
            "journal",
            "article",
            "report",
            "digital_objects",
        )
    )
    serializer_class = ResourceSerializer
    permission_classes = [IsAuthenticated, HasRole]
    required_roles = CATALOGUE_MANAGER_ROLES

    def perform_create(self, serializer):
        resource = services.create_resource(
            serializer.validated_data,
            actor=self.request.user,
            request=self.request,
        )
        serializer.instance = resource

    def perform_update(self, serializer):
        resource = services.update_resource(
            serializer.instance,
            serializer.validated_data,
            actor=self.request.user,
            request=self.request,
        )
        serializer.instance = resource

    @action(detail=False, methods=["get"], url_path="metadata")
    def metadata(self, request):
        """Form options, so the workspace uses the same vocabulary as the API."""
        resource_types = resource_type_options(active_only=False)
        categories = category_options(active_only=False)
        return Response(
            {
                "resource_types": [
                    {"value": row["value"], "label": row["label"]} for row in resource_types
                ],
                "resource_type_options": resource_types,
                "access_levels": _options(Resource.AccessLevel.choices),
                "languages": _options(Resource.Language.choices),
                "ownerships": _options(Resource.Ownership.choices),
                "categories": [
                    {"value": row["value"], "label": row["label"]} for row in categories
                ],
                "category_options": categories,
                "statuses": _options(Resource.ResourceStatus.choices),
                "creator_roles": _options(ResourceCreator.Role.choices),
                "carriers": _options(Resource.Carrier.choices),
                "acquisition_models": _options(Resource.AcquisitionModel.choices),
                "access_scopes": _options(Resource.AccessScope.choices),
                "file_formats": _options(Resource.FileFormat.choices),
                "wcag_levels": _options(Resource.WcagLevel.choices),
                "physical": [row for row in resource_types if row["is_physical"]],
                "digital": [row for row in resource_types if row["is_digital"]],
            }
        )

    @action(detail=True, methods=["post"], url_path="publish")
    def publish(self, request, pk=None):
        resource = services.publish_resource(self.get_object(), actor=request.user, request=request)
        return Response(self.get_serializer(resource).data)

    @action(detail=True, methods=["post"], url_path="submit-review")
    def submit_review(self, request, pk=None):
        resource = services.submit_for_review(
            self.get_object(), actor=request.user, request=request
        )
        return Response(self.get_serializer(resource).data)

    @action(detail=True, methods=["post"], url_path="archive")
    def archive(self, request, pk=None):
        resource = services.archive_resource(self.get_object(), actor=request.user, request=request)
        return Response(self.get_serializer(resource).data)

    @action(detail=True, methods=["post"], url_path="restore")
    def restore(self, request, pk=None):
        resource = services.restore_resource(self.get_object(), actor=request.user, request=request)
        return Response(self.get_serializer(resource).data)

    @action(detail=True, methods=["post"], url_path="reindex")
    def reindex(self, request, pk=None):
        """Retry the search-index write after a failed attempt.

        The response is still a successful read of the saved row; ``index_status``
        tells staff whether the retry worked.
        """
        resource = services.reindex_resource(self.get_object(), actor=request.user, request=request)
        return Response(self.get_serializer(resource).data)

    @action(
        detail=True,
        methods=["get", "post", "delete"],
        url_path="cover",
        parser_classes=[MultiPartParser, FormParser],
        throttle_classes=[UploadRateThrottle],
    )
    def cover(self, request, pk=None):
        """See (GET), replace (POST, multipart ``file``) or remove (DELETE) the cover image."""
        resource = self.get_object()
        if request.method == "GET":
            # Drafts too, so staff can check the cover before publishing.
            return _cover_response(resource, cache="private, no-store")
        if request.method == "DELETE":
            resource = services.remove_cover(resource, actor=request.user, request=request)
        else:
            resource = services.upload_cover(
                resource, _uploaded(request), actor=request.user, request=request
            )
        return Response(self.get_serializer(resource).data)


class ResourceAccessView(APIView):
    """Whether the caller may read a resource, and which plans would open it (ILMDAS-547).

    Open to everyone, signed in or not. Drafts answer 404 to anyone but catalogue
    staff, so their existence isn't revealed. Search and reader screens (ILMDAS-41,
    ILMDAS-55) call this instead of checking access levels themselves.
    """

    permission_classes = [AllowAny]
    throttle_classes = CATALOGUE_THROTTLES

    def get(self, request, pk: int):
        resource = get_object_or_404(Resource, pk=pk)
        decision = access.can_read(request.user, resource)
        if decision.reason == access.NOT_FOUND:
            raise Http404
        return Response(access.access_payload(resource, decision))


class _NoFormatOverride:
    URL_FORMAT_OVERRIDE = None


class FormatIsAFilterNegotiation(DefaultContentNegotiation):
    """Read ``?format=`` as the catalogue tab, not as DRF's renderer override.

    Otherwise ``?format=video`` asks for a "video" renderer and answers 404.
    """

    settings = _NoFormatOverride()


class PublicCatalogueViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """The public catalogue: browse, search and open records by format tab (ILMDAS-41).

    Open to everyone. Lists only published records that are public, members-only or
    restricted (``public.public_queryset``); each carries whether the caller may read
    it. Staff-only records and drafts answer 404 here, even to staff.

    ``GET items/?format=&q=&category=&language=&access=&sort=&page=``
    ``GET items/<id>/`` adds the description and the plans that would open the record.
    ``GET items/facets/?format=`` counts records per tab, and per subject in a tab.
    """

    permission_classes = [AllowAny]
    throttle_classes = CATALOGUE_THROTTLES
    pagination_class = CataloguePagination
    content_negotiation_class = FormatIsAFilterNegotiation

    def get_serializer_class(self):
        return PublicItemDetailSerializer if self.action == "retrieve" else PublicItemSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["reader"] = access.reader_context(self.request.user)
        return context

    def get_queryset(self):
        if self.action == "retrieve":
            return public_queryset().prefetch_related("copies")
        if self.action != "list":
            return public_queryset()
        query = CatalogueQuerySerializer(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        filters = query.validated_data

        queryset = public_queryset(filters["format"])
        if filters["q"]:
            text = filters["q"]
            # Approved transcripts match too, but only on objects this reader may open,
            # so a hit never reveals text the reader cannot see (ILMDAS-53, ILMDAS-180).
            transcript_hits = (
                deliverable(DigitalObject.objects.all())
                .filter(
                    access.openable_objects_q(access.reader_context(self.request.user)),
                    ocr_status=DigitalObject.OcrStatus.APPROVED,
                    transcript__icontains=text,
                )
                .values("resource_id")
            )
            queryset = queryset.filter(
                Q(title__icontains=text)
                | Q(creator__icontains=text)
                | Q(identifier__icontains=text)
                | Q(pk__in=transcript_hits)
            )
        if filters["category"]:
            queryset = queryset.filter(
                Q(category=filters["category"]) | Q(categories__code=filters["category"])
            ).distinct()
        if filters["type"]:
            queryset = queryset.filter(resource_type=filters["type"])
        physical = filters["physical"]
        if physical not in ("", None):
            wanted = physical in ("1", "true", "yes")
            physical_codes = [row["code"] for row in resource_type_options() if row["is_physical"]]
            clause = Q(resource_type__in=physical_codes) | Q(resource_type_ref__is_physical=True)
            queryset = queryset.filter(clause if wanted else ~clause)
        digital = filters["digital"]
        if digital not in ("", None):
            wanted = digital in ("1", "true", "yes")
            digital_codes = [row["code"] for row in resource_type_options() if row["is_digital"]]
            clause = Q(resource_type__in=digital_codes) | Q(resource_type_ref__is_digital=True)
            queryset = queryset.filter(clause if wanted else ~clause)
        if filters["language"]:
            queryset = queryset.filter(language=filters["language"])
        if filters["access"] == "public":
            queryset = queryset.filter(access_level=Resource.AccessLevel.PUBLIC)
        elif filters["access"] == "member":
            queryset = queryset.exclude(access_level=Resource.AccessLevel.PUBLIC)
        if filters["sort"] == "title":
            return queryset.order_by(Lower("title"), "id")
        return queryset.order_by(F("published_at").desc(nulls_last=True), "-id")

    @action(detail=False, methods=["get"], url_path="facets")
    def facets(self, request):
        """Records per format tab, and per subject within the chosen tab (zeros included)."""
        query = CatalogueQuerySerializer(data={"format": request.query_params.get("format", "all")})
        query.is_valid(raise_exception=True)
        format_code = query.validated_data["format"]

        formats = dict.fromkeys(FORMATS, 0)
        physical = dict.fromkeys(
            [row["code"] for row in resource_type_options() if row["is_physical"]], 0
        )
        digital = dict.fromkeys(
            [row["code"] for row in resource_type_options() if row["is_digital"]], 0
        )
        types = dict.fromkeys([row["code"] for row in resource_type_options()], 0)
        type_flags_by_code = {
            row["code"]: (row["is_physical"], row["is_digital"]) for row in resource_type_options()
        }
        for row in public_queryset().values("resource_type").annotate(total=Count("id")):
            formats["all"] += row["total"]
            code = row["resource_type"]
            tab = format_of(code)
            if tab:
                formats[tab] += row["total"]
            if code in types:
                types[code] += row["total"]
            flags = type_flags_by_code.get(code)
            if flags is None:
                ref = ResourceType.objects.filter(code=code).first()
                if ref is not None:
                    flags = (ref.is_physical, ref.is_digital)
                    if flags[0] and code not in physical:
                        physical[code] = 0
                    if flags[1] and code not in digital:
                        digital[code] = 0
            if flags:
                if flags[0]:
                    physical[code] = physical.get(code, 0) + row["total"]
                if flags[1]:
                    digital[code] = digital.get(code, 0) + row["total"]

        category_rows = category_options()
        configured_categories = ResourceCategory.objects.exists()
        categories = dict.fromkeys(
            [row["code"] for row in category_rows]
            if configured_categories
            else list(Resource.Category.values),
            0,
        )
        rows = public_queryset(format_code).values("category").annotate(total=Count("id"))
        for row in rows:
            if row["category"] in categories:
                categories[row["category"]] += row["total"]
        return Response(
            {
                "formats": formats,
                "categories": categories,
                "types": types,
                "physical": physical,
                "digital": digital,
                "resource_types": [row for row in resource_type_options(active_only=False)],
                "category_options": category_rows,
            }
        )

    @action(detail=True, methods=["get"], url_path="cover")
    def cover(self, request, pk=None):
        """The cover image of any listed record. Covers are not restricted, so they cache."""
        return _cover_response(self.get_object(), cache="public, max-age=86400")

    def _open(self, request, resource: Resource, obj: DigitalObject):
        """Stream one of the record's files to a reader the access rules allow.

        Checked on every request: the Read, Watch and Listen buttons are only shortcuts
        (ILMDAS-61). Anonymous callers get 401 and other refusals 403. A refused
        restricted item is audited. Each open is audited once, not once per byte range.
        """
        decision = access.decide(
            access.reader_context(request.user), resource, obj.access_level or None
        )
        if not decision.allowed:
            if obj.effective_access_level == Resource.AccessLevel.RESTRICTED:
                record_audit_event(
                    action="catalogue.item.denied",
                    object_type="DigitalObject",
                    object_id=str(obj.pk),
                    details={"resource": resource.identifier, "reason": decision.reason},
                    request=request,
                    outcome=AuditOutcome.DENIED,
                )
            if decision.reason == access.SIGN_IN:
                raise NotAuthenticated()
            raise PermissionDenied("Your membership does not include this item.")
        range_header = request.headers.get("Range", "")
        head = request.method == "HEAD"
        response = delivery.stream_response(obj, range_header, head=head)
        if not head and response.status_code < 400 and delivery.wants_start(range_header):
            record_audit_event(
                action="catalogue.item.opened",
                object_type="Resource",
                object_id=str(resource.pk),
                details={"identifier": resource.identifier, "object": obj.identifier},
                request=request,
            )
        return response

    @action(detail=True, methods=["get"], url_path="read", throttle_classes=MEDIA_THROTTLES)
    def read(self, request, pk=None):
        """The first PDF this reader may open, for the e-book reader (ILMDAS-55).

        The same rule as ``media[].can_open`` in the detail, so "Read online" opens the
        file it promised. When none may be opened, the first PDF gives the refusal.
        """
        resource = self.get_object()
        pdfs = list(deliverable(resource.digital_objects.all()).filter(kind=DigitalObject.Kind.PDF))
        if not pdfs:
            raise Http404
        reader = access.reader_context(request.user)
        obj = next(
            (
                pdf
                for pdf in pdfs
                if access.decide(reader, resource, pdf.access_level or None).allowed
            ),
            pdfs[0],
        )
        return self._open(request, resource, obj)

    @action(
        detail=True,
        methods=["get"],
        url_path=r"media/(?P<object_id>[0-9]+)",
        throttle_classes=MEDIA_THROTTLES,
    )
    def media(self, request, pk=None, object_id=None):
        """One of the record's files (``media[].id`` in the detail), in byte ranges, so
        players can seek (SRS FR-ARC-006). Masters are never served here.
        """
        resource = self.get_object()
        obj = deliverable(resource.digital_objects.all()).filter(pk=object_id).first()
        if obj is None:
            raise Http404
        return self._open(request, resource, obj)
