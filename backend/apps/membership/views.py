"""Membership API: public plans, plan management, requests and the approval queue."""

from __future__ import annotations

from typing import Any

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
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

from . import services
from .constants import MEMBER_MANAGER_ROLES, MEMBERSHIP_APPROVER_ROLES, PLAN_MANAGER_ROLES
from .models import Member, MembershipDocument, MembershipPlan, MembershipRequest
from .serializers import (
    CreateRequestSerializer,
    DocumentSerializer,
    MemberListSerializer,
    MemberSerializer,
    MembershipRequestSerializer,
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

    def get(self, request):
        plans = MembershipPlan.objects.filter(is_active=True)
        return Response(PublicPlanSerializer(plans, many=True).data)


class PlanManageViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Staff create, edit and retire plans. Plans are retired, never deleted."""

    queryset = MembershipPlan.objects.all()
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


# ---- A guest's own membership (ILMDAS-554) ----


class MyMembershipView(APIView):
    """The signed-in account's current subscription and its requests."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        subscription = services.current_subscription(request.user)
        requests = MembershipRequest.objects.filter(user=request.user).prefetch_related("documents")
        return Response(
            {
                "isMember": request.user.is_member,
                "subscription": SubscriptionSerializer(subscription).data if subscription else None,
                "requests": MembershipRequestSerializer(requests, many=True).data,
            }
        )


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
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Staff register and maintain members. Identifiers are generated server-side."""

    queryset = Member.objects.select_related("category", "user").all()
    serializer_class = MemberSerializer
    permission_classes = [IsAuthenticated, HasRole]
    required_roles = MEMBER_MANAGER_ROLES

    def get_serializer_class(self):
        if self.action == "list":
            return MemberListSerializer
        return MemberSerializer

    def perform_create(self, serializer):
        member = services.create_member(
            serializer.validated_data,
            actor=self.request.user,
            request=self.request,
            confirm_duplicate=serializer.validated_data.get("confirm_duplicate", False),
        )
        serializer.instance = member

    def perform_update(self, serializer):
        member = services.update_member(
            serializer.instance,
            serializer.validated_data,
            actor=self.request.user,
            request=self.request,
            confirm_duplicate=serializer.validated_data.get("confirm_duplicate", False),
        )
        serializer.instance = member


class MemberDuplicateCheckView(APIView):
    """Warn staff about a possible duplicate without revealing existing details."""

    permission_classes = [IsAuthenticated, HasRole]
    required_roles = MEMBER_MANAGER_ROLES

    def get(self, request):
        first_name = request.query_params.get("first_name", "")
        last_name = request.query_params.get("last_name", "")
        if not first_name.strip() or not last_name.strip():
            raise ValidationError({"name": ["Enter a first and last name to check."]})
        match = services.find_duplicate_member(
            first_name=first_name,
            last_name=last_name,
            email=request.query_params.get("email", ""),
            phone=request.query_params.get("phone", ""),
        )
        return Response({"duplicate": match is not None})
