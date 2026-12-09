"""Membership API: public plans, plan management, requests and the approval queue."""

from __future__ import annotations

from typing import Any

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.http import content_disposition_header
from rest_framework import mixins, status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasRole
from apps.accounts.throttling import UploadRateThrottle
from apps.audit.models import record_audit_event
from apps.circulation import services as circulation
from apps.core.throttling import PUBLIC_CONTENT_THROTTLES

from . import services
from .constants import (
    MEMBER_MANAGER_ROLES,
    MEMBERSHIP_APPROVER_ROLES,
    PLAN_MANAGER_ROLES,
    REFERENCE_DATA_ROLES,
)
from .models import (
    Member,
    MemberCategory,
    MembershipDocument,
    MembershipPlan,
    MembershipRequest,
    MemberStatus,
)
from .serializers import (
    CreateRequestSerializer,
    DocumentSerializer,
    MemberCategorySerializer,
    MemberListSerializer,
    MemberSelfSerializer,
    MemberSerializer,
    MembershipRequestSerializer,
    MemberStatusSerializer,
    PlanManageSerializer,
    PublicPlanSerializer,
    RecordPaymentSerializer,
    RejectSerializer,
    StaffMembershipRequestSerializer,
    SubscriptionSerializer,
)

# ---- Plans (ILMDAS-553) ----


class PublicPlanListView(APIView):
    """Active plans with prices, for guests choosing a membership."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = PUBLIC_CONTENT_THROTTLES

    def get(self, request):
        plans = MembershipPlan.objects.filter(is_active=True, category__is_active=True)
        plans = plans.select_related("category")
        return Response(PublicPlanSerializer(plans, many=True).data)


class PlanManageViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Staff create, edit and retire plans. Plans are retired, never deleted."""

    queryset = MembershipPlan.objects.select_related("category")
    serializer_class = PlanManageSerializer
    permission_classes = [IsAuthenticated, HasRole]
    required_roles = PLAN_MANAGER_ROLES

    def _audit(self, action: str, plan: MembershipPlan, **details: Any) -> None:
        record_audit_event(
            action=action,
            actor=self.request.user,
            object_type="MembershipPlan",
            object_id=str(plan.pk),
            details={"plan": plan.slug, **details},
            request=self.request,
        )

    def perform_create(self, serializer):
        plan = serializer.save()
        self._audit("membership.plan.created", plan, price=str(plan.price))

    def perform_update(self, serializer):
        was_active = serializer.instance.is_active
        plan = serializer.save()
        self._audit("membership.plan.updated", plan, price=str(plan.price))
        if was_active and not plan.is_active:
            self._audit("membership.plan.retired", plan)


# ---- Reference data: member categories and statuses (ILMDAS-33) ----


class ReferenceDataViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Values a system administrator adds, edits and retires. Never deleted.

    Staff who pick these values on other screens may read them: ``read_roles``.
    ``?active=1`` lists only the values still in use.
    """

    permission_classes = [IsAuthenticated, HasRole]
    read_roles: tuple[str, ...] = ()
    audit_object_type = ""
    audit_prefix = ""

    @property
    def required_roles(self) -> tuple[str, ...]:
        if self.action in ("list", "retrieve"):
            return (*REFERENCE_DATA_ROLES, *self.read_roles)
        return REFERENCE_DATA_ROLES

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.query_params.get("active") in ("1", "true"):
            queryset = queryset.filter(is_active=True)
        return queryset

    def _audit(self, action: str, value: Any, **details: Any) -> None:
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
        was_active = instance.is_active
        changed = sorted(
            field
            for field, value in serializer.validated_data.items()
            if getattr(instance, field) != value
        )
        value = serializer.save()
        if changed:
            self._audit("updated", value, fields=changed)
        if was_active and not value.is_active:
            self._audit("retired", value)


class MemberCategoryManageViewSet(ReferenceDataViewSet):
    """Member categories (FR-MEM-003). Plan managers read them for the plan form."""

    queryset = MemberCategory.objects.all()
    serializer_class = MemberCategorySerializer
    read_roles = PLAN_MANAGER_ROLES
    audit_object_type = "MemberCategory"
    audit_prefix = "membership.category"


class MemberStatusManageViewSet(ReferenceDataViewSet):
    """Member statuses (FR-MEM-007). Member managers read them for the member form."""

    queryset = MemberStatus.objects.all()
    serializer_class = MemberStatusSerializer
    read_roles = MEMBER_MANAGER_ROLES
    audit_object_type = "MemberStatus"
    audit_prefix = "membership.status"


# ---- A guest's own membership (ILMDAS-554) ----


class MyMembershipView(APIView):
    """The signed-in account's current subscription, member identifiers and requests."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        subscription = services.current_subscription(request.user)
        upcoming = services.upcoming_subscription(request.user)
        requests = MembershipRequest.objects.filter(user=request.user).prefetch_related("documents")
        member = Member.objects.select_related("status").filter(user=request.user).first()
        return Response(
            {
                "isMember": request.user.is_member,
                "subscription": SubscriptionSerializer(subscription).data if subscription else None,
                "upcoming_subscription": SubscriptionSerializer(upcoming).data
                if upcoming
                else None,
                "renewal": self._renewal(request.user, subscription, upcoming, requests),
                "member": (
                    {
                        "member_number": member.member_number,
                        "digital_id": member.digital_id,
                        "status": member.status_id,
                        "status_name": member.status.name,
                        "is_active_member": member.is_active_member,
                    }
                    if member
                    else None
                ),
                "requests": MembershipRequestSerializer(requests, many=True).data,
            }
        )

    @staticmethod
    def _renewal(user, subscription, upcoming, requests) -> dict[str, Any]:
        """Whether the account can subscribe again now, and to which plan first (ILMDAS-547).

        A guest or a member whose plan ended can request any plan; a current member only
        from ``opens_at``, the start of the renewal window. ``last_plan`` is the plan of
        the most recent subscription, offered first while it is still available.
        """
        last = services.last_subscription(user)
        opens_at = services.renewal_opens_at(subscription) if subscription else None
        has_open_request = any(r.is_open for r in requests)
        # A suspended member can't renew, in a paid period or after it; staff lift the
        # suspension. A member who only lapsed to inactive can join again.
        suspended = services.is_held(user, subscription)
        can_renew = (
            not has_open_request
            and not suspended
            and upcoming is None
            and (opens_at is None or timezone.now() >= opens_at)
        )
        last_plan = last.plan if last else None
        last_plan_available = bool(
            last_plan and last_plan.is_active and last_plan.category.is_active
        )
        return {
            "can_renew": can_renew,
            "opens_at": opens_at,
            "last_plan": PublicPlanSerializer(last_plan).data if last_plan_available else None,
            "last_ended_at": last.ends_at if last and subscription is None else None,
        }


class MyProfileView(APIView):
    """The signed-in account's own profile and circulation history (ILMDAS-35).

    Read-only. The path takes no account or member id, and any id in the query string
    is ignored: the data is always the authenticated caller's, so one member can never
    read another's history.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        # An early renewal that has started moves the category before it is shown.
        services.start_due_renewals(user)
        member = Member.objects.select_related("category", "status").filter(user=user).first()
        subscription = services.current_subscription(user)
        response = Response(
            {
                "account": {
                    "username": user.get_username(),
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "email": user.email,
                },
                "isMember": user.is_member,
                "member": MemberSelfSerializer(member).data if member else None,
                "subscription": SubscriptionSerializer(subscription).data if subscription else None,
                "loans": circulation.member_loans(user),
            }
        )
        # Personal data (contact details, digital ID, loans): never cache it.
        response["Cache-Control"] = "no-store"
        return response


class MembershipRequestCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = CreateRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership_request = services.create_request(
            request.user, serializer.validated_data["plan"], request=request
        )
        return Response(
            MembershipRequestSerializer(membership_request).data,
            status=status.HTTP_201_CREATED,
        )


class MembershipDocumentUploadView(APIView):
    """Upload a supporting document to one's own open request (multipart field ``file``)."""

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [UploadRateThrottle]

    def post(self, request, pk: int):
        # Another account's request is reported as missing, not forbidden.
        membership_request = get_object_or_404(MembershipRequest, pk=pk, user=request.user)
        uploaded = request.FILES.get("file")
        if uploaded is None:
            raise ValidationError({"file": ["Attach a file."]})
        document = services.upload_document(
            membership_request, uploaded, actor=request.user, request=request
        )
        return Response(DocumentSerializer(document).data, status=status.HTTP_201_CREATED)


# ---- Staff approval queue (ILMDAS-554) ----


class StaffRequestMixin:
    permission_classes = [IsAuthenticated, HasRole]
    required_roles = MEMBERSHIP_APPROVER_ROLES

    def get_request_or_404(self, pk: int) -> MembershipRequest:
        return get_object_or_404(MembershipRequest.objects.select_related("user", "plan"), pk=pk)


class MembershipRequestQueueView(StaffRequestMixin, APIView):
    """Requests for staff, filtered by ``?status=`` (default: awaiting approval)."""

    def get(self, request):
        wanted = request.query_params.get("status", MembershipRequest.Status.AWAITING_APPROVAL)
        if wanted not in MembershipRequest.Status.values:
            choices = ", ".join(MembershipRequest.Status.values)
            raise ValidationError({"status": [f"Use one of: {choices}."]})
        queue = (
            MembershipRequest.objects.filter(status=wanted)
            .select_related("user", "plan")
            .prefetch_related("documents")
            .order_by("created_at", "id")
        )
        return Response(
            StaffMembershipRequestSerializer(queue, many=True, context={"request": request}).data
        )


class RecordPaymentView(StaffRequestMixin, APIView):
    def post(self, request, pk: int):
        serializer = RecordPaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = services.record_payment(
            self.get_request_or_404(pk),
            method=serializer.validated_data["method"],
            reference=serializer.validated_data["reference"],
            actor=request.user,
            request=request,
        )
        return Response(
            StaffMembershipRequestSerializer(updated, context={"request": request}).data
        )


class StaffDocumentMixin(StaffRequestMixin):
    def get_document_or_404(self, pk: int) -> MembershipDocument:
        return get_object_or_404(
            MembershipDocument.objects.select_related("request__user", "request__plan"), pk=pk
        )


class DocumentFileView(StaffDocumentMixin, APIView):
    """Staff download an uploaded document to check it before approval.

    The bytes go through the API so the private bucket is never exposed to browsers,
    and every view is audited.
    """

    def get(self, request, pk: int):
        document = self.get_document_or_404(pk)
        body = services.read_document(document, actor=request.user, request=request)
        response = HttpResponse(body, content_type=document.content_type)
        # Never None with as_attachment=True; the fallback only satisfies the type.
        response["Content-Disposition"] = (
            content_disposition_header(as_attachment=True, filename=document.original_name)
            or "attachment"
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "no-store"
        return response


class VerifyDocumentView(StaffDocumentMixin, APIView):
    def post(self, request, pk: int):
        document = services.verify_document(
            self.get_document_or_404(pk), actor=request.user, request=request
        )
        return Response(DocumentSerializer(document).data)


class ApproveRequestView(StaffRequestMixin, APIView):
    def post(self, request, pk: int):
        approved, subscription = services.approve(
            self.get_request_or_404(pk), actor=request.user, request=request
        )
        body = StaffMembershipRequestSerializer(approved, context={"request": request}).data
        body["subscription"] = SubscriptionSerializer(subscription).data
        return Response(body)


class RejectRequestView(StaffRequestMixin, APIView):
    def post(self, request, pk: int):
        serializer = RejectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rejected = services.reject(
            self.get_request_or_404(pk),
            actor=request.user,
            reason=serializer.validated_data["reason"],
            request=request,
        )
        return Response(
            StaffMembershipRequestSerializer(rejected, context={"request": request}).data
        )


# ---- Member register (ILMDAS-32) ----


class MemberManageViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Staff view and maintain members.

    There is no create: a member record is made when a paid membership request is
    approved (see ``services.approve``).
    """

    queryset = Member.objects.select_related("category", "status", "user").all()
    serializer_class = MemberSerializer
    permission_classes = [IsAuthenticated, HasRole]
    required_roles = MEMBER_MANAGER_ROLES

    def get_queryset(self):
        # Early renewals that have started move their members' category first, so
        # staff never see the previous plan's category (ILMDAS-547).
        services.start_due_renewals()
        return super().get_queryset()

    def get_serializer_class(self):
        if self.action == "list":
            return MemberListSerializer
        return MemberSerializer

    def perform_update(self, serializer):
        serializer.instance = services.update_member(
            serializer.instance,
            serializer.validated_data,
            actor=self.request.user,
            request=self.request,
        )
