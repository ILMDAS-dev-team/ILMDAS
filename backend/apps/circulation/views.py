"""Circulation API: scanning, requests, loans, returns, fines and labels."""

from __future__ import annotations

from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.constants import ROLE_LIBRARIAN, ROLE_MANAGER, ROLE_SYSTEM_ADMINISTRATOR
from apps.accounts.permissions import HasRole

from . import labels, services
from .models import BorrowingRequest, Fine, Loan, PhysicalItem
from .serializers import (
    BorrowingRequestSerializer,
    FineCreateSerializer,
    FineSerializer,
    LoanSerializer,
    MemberCirculationSerializer,
    PhysicalItemCreateSerializer,
    PhysicalItemSerializer,
    RejectRequestSerializer,
    ReturnConfirmSerializer,
    ReturnPreviewSerializer,
    WaiveFineSerializer,
)

CIRCULATION_STAFF_ROLES = (ROLE_LIBRARIAN, ROLE_MANAGER, ROLE_SYSTEM_ADMINISTRATOR)


def _is_circulation_staff(user) -> bool:
    return bool(
        user
        and user.is_authenticated
        and (user.is_superuser or user.has_any_role(*CIRCULATION_STAFF_ROLES))
    )


class StaffCirculationMixin:
    request: Request
    permission_classes = [IsAuthenticated, HasRole]
    required_roles = CIRCULATION_STAFF_ROLES

    def require_staff(self) -> None:
        if not _is_circulation_staff(self.request.user):
            raise PermissionDenied("Circulation staff access is required.")


# ---- Physical copies and QR labels ----------------------------------------------


class IdentifyPhysicalItemView(APIView):
    """Resolve a scanned or typed barcode to one physical copy."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        item = services.identify_item(request.query_params.get("barcode"))
        if item is None:
            return Response(
                {"detail": "No physical item matches this barcode."},
                status=status.HTTP_404_NOT_FOUND,
            )
        response = Response(PhysicalItemSerializer(item).data)
        response["Cache-Control"] = "no-store"
        return response


class PhysicalItemViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Staff list and register physical copies, used by the QR management panel."""

    serializer_class = PhysicalItemSerializer
    permission_classes = [IsAuthenticated, HasRole]
    required_roles = CIRCULATION_STAFF_ROLES

    def get_serializer_class(self):
        if self.action == "create":
            return PhysicalItemCreateSerializer
        return PhysicalItemSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = services.register_physical_item(
            serializer.validated_data["resource"],
            dict(serializer.validated_data),
            actor=request.user,
        )
        return Response(PhysicalItemSerializer(item).data, status=status.HTTP_201_CREATED)

    def get_queryset(self):
        queryset = PhysicalItem.objects.select_related("resource").all()
        params = self.request.query_params
        search = params.get("q", "").strip()
        if search:
            queryset = queryset.filter(
                Q(barcode__icontains=search)
                | Q(call_number__icontains=search)
                | Q(resource__title__icontains=search)
                | Q(resource__creator__icontains=search)
                | Q(resource__identifier__icontains=search)
            )
        status_value = params.get("status")
        if status_value in PhysicalItem.Status.values:
            queryset = queryset.filter(status=status_value)
        loanable = params.get("loanable")
        if loanable in ("1", "true", "True"):
            queryset = queryset.filter(loanable=True)
        resource = params.get("resource")
        if resource:
            queryset = queryset.filter(resource_id=resource)
        return queryset.order_by("call_number", "barcode")


def _label_response(content: bytes, filename: str, content_type: str, *, inline=False):
    response = HttpResponse(content, content_type=content_type)
    disposition = "inline" if inline else "attachment"
    response["Content-Disposition"] = f'{disposition}; filename="{filename}"'
    response["Cache-Control"] = "no-store"
    return response


class PhysicalItemQRCodeView(StaffCirculationMixin, APIView):
    """High-resolution PNG or SVG QR code for one physical copy."""

    output_format = "png"

    def get(self, request, pk: int):
        item = get_object_or_404(PhysicalItem.objects.select_related("resource"), pk=pk)
        wanted = (self.output_format or request.query_params.get("format", "png")).lower()
        if wanted == "svg":
            return _label_response(
                labels.qr_svg(item.barcode),
                f"{item.barcode}.svg",
                "image/svg+xml",
                inline=True,
            )
        try:
            target = int(request.query_params.get("size", "1024"))
        except ValueError:
            target = 1024
        target = max(128, min(target, 2048))
        return _label_response(
            labels.qr_png(item.barcode, target_pixels=target),
            f"{item.barcode}.png",
            "image/png",
            inline=True,
        )


class PhysicalItemLabelView(StaffCirculationMixin, APIView):
    """A single A4 label PDF for one physical copy."""

    def get(self, request, pk: int):
        item = get_object_or_404(PhysicalItem.objects.select_related("resource"), pk=pk)
        return _label_response(
            labels.label_pdf([item]),
            f"{item.barcode}-label.pdf",
            "application/pdf",
        )


class BulkPhysicalItemLabelView(StaffCirculationMixin, APIView):
    """A combined A4 label PDF for selected copies (``?ids=1,2,3``)."""

    def get(self, request):
        raw_ids = request.query_params.getlist("ids")
        if len(raw_ids) == 1 and "," in raw_ids[0]:
            raw_ids = raw_ids[0].split(",")
        try:
            ids = sorted({int(value) for value in raw_ids if str(value).strip()})
        except ValueError as error:
            raise ValidationError({"ids": ["Use comma-separated physical item ids."]}) from error
        if not ids:
            raise ValidationError({"ids": ["Select at least one physical item."]})
        if len(ids) > 200:
            raise ValidationError({"ids": ["Select at most 200 physical items at once."]})
        items = list(
            PhysicalItem.objects.select_related("resource")
            .filter(pk__in=ids)
            .order_by("call_number", "barcode")
        )
        if not items:
            raise ValidationError({"ids": ["No physical items match those ids."]})
        return _label_response(labels.label_pdf(items), "ilmdas-labels.pdf", "application/pdf")


# ---- Member borrowing requests --------------------------------------------------


class BorrowingRequestViewSet(viewsets.ModelViewSet):
    """A member submits and cancels requests; staff decide them."""

    serializer_class = BorrowingRequestSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        queryset = BorrowingRequest.objects.select_related(
            "member__user", "physical_item__resource", "processed_by"
        )
        user = self.request.user
        if not _is_circulation_staff(user):
            member = services.member_for(user)
            if member is None:
                return queryset.none()
            queryset = queryset.filter(member=member)

        params = self.request.query_params
        status_value = params.get("status")
        if status_value in BorrowingRequest.Status.values:
            queryset = queryset.filter(status=status_value)
        search = params.get("q", "").strip()
        if search:
            queryset = queryset.filter(
                Q(member__first_name__icontains=search)
                | Q(member__last_name__icontains=search)
                | Q(member__member_number__icontains=search)
                | Q(physical_item__resource__title__icontains=search)
                | Q(physical_item__barcode__icontains=search)
            )
        member_id = params.get("member")
        if member_id and _is_circulation_staff(user):
            queryset = queryset.filter(member_id=member_id)
        return queryset.order_by("-created_at", "-id")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = serializer.validated_data["physical_item"]
        borrowing_request = services.create_borrowing_request(request.user, item)
        return Response(
            self.get_serializer(borrowing_request).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        if not _is_circulation_staff(request.user):
            raise PermissionDenied("Only library staff can approve requests.")
        loan = services.approve_request(int(pk), request.user)
        return Response(LoanSerializer(loan).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        if not _is_circulation_staff(request.user):
            raise PermissionDenied("Only library staff can reject requests.")
        serializer = RejectRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        borrowing_request = services.reject_request(
            int(pk), request.user, serializer.validated_data["reason"]
        )
        return Response(self.get_serializer(borrowing_request).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        borrowing_request = services.cancel_request(int(pk), request.user)
        return Response(self.get_serializer(borrowing_request).data)


# ---- Loans and returns ----------------------------------------------------------


class LoanViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Staff loan lists, including the return history."""

    serializer_class = LoanSerializer
    permission_classes = [IsAuthenticated, HasRole]
    required_roles = CIRCULATION_STAFF_ROLES

    def get_queryset(self):
        services.refresh_overdue_loans()
        queryset = (
            Loan.objects.select_related(
                "member__user", "physical_item__resource", "approved_by", "return_processed_by"
            )
            .prefetch_related("fines")
            .all()
        )
        params = self.request.query_params
        status_value = params.get("status")
        if status_value in Loan.Status.values:
            queryset = queryset.filter(status=status_value)
        if params.get("overdue") in ("1", "true", "True"):
            queryset = queryset.filter(status=Loan.Status.OVERDUE)
        search = params.get("q", "").strip()
        if search:
            queryset = queryset.filter(
                Q(member__first_name__icontains=search)
                | Q(member__last_name__icontains=search)
                | Q(member__member_number__icontains=search)
                | Q(physical_item__barcode__icontains=search)
                | Q(physical_item__resource__title__icontains=search)
            )
        member_id = params.get("member")
        if member_id:
            queryset = queryset.filter(member_id=member_id)
        return queryset.order_by("-created_at", "-id")

    @action(detail=False, methods=["get"])
    def history(self, request):
        queryset = self.get_queryset().filter(status=Loan.Status.RETURNED)
        return Response(self.get_serializer(queryset, many=True).data)


class ActiveLoanListView(APIView):
    """Compatibility endpoint for the dashboard's active-loan summary."""

    permission_classes = [IsAuthenticated, HasRole]
    required_roles = CIRCULATION_STAFF_ROLES

    def get(self, request):
        services.refresh_overdue_loans()
        loans = (
            Loan.objects.filter(status__in=[Loan.Status.ACTIVE, Loan.Status.OVERDUE])
            .select_related("member__user", "physical_item__resource")
            .prefetch_related("fines")
            .order_by("due_date", "id")
        )
        return Response(LoanSerializer(loans, many=True).data)


class ReturnPreviewView(StaffCirculationMixin, APIView):
    def get(self, request):
        preview = services.return_preview(request.query_params.get("barcode"))
        response = Response(ReturnPreviewSerializer(preview).data)
        response["Cache-Control"] = "no-store"
        return response


class ReturnConfirmView(StaffCirculationMixin, APIView):
    def post(self, request):
        serializer = ReturnConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        loan = services.confirm_return(
            serializer.validated_data["barcode"],
            request.user,
            condition=serializer.validated_data["condition"],
            notes=serializer.validated_data.get("notes", ""),
        )
        return Response(LoanSerializer(loan).data)


class ReturnHistoryView(StaffCirculationMixin, APIView):
    def get(self, request):
        queryset = (
            Loan.objects.filter(status=Loan.Status.RETURNED)
            .select_related("member__user", "physical_item__resource", "return_processed_by")
            .prefetch_related("fines")
            .order_by("-actual_return_date", "-id")
        )
        search = request.query_params.get("q", "").strip()
        if search:
            queryset = queryset.filter(
                Q(member__first_name__icontains=search)
                | Q(member__last_name__icontains=search)
                | Q(member__member_number__icontains=search)
                | Q(physical_item__resource__title__icontains=search)
                | Q(physical_item__barcode__icontains=search)
            )
        return Response(LoanSerializer(queryset, many=True).data)


# ---- Fines ----------------------------------------------------------------------


class FineViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Staff fine records. Paying or waiving records a decision, not a payment gateway."""

    serializer_class = FineSerializer
    permission_classes = [IsAuthenticated, HasRole]
    required_roles = CIRCULATION_STAFF_ROLES

    def get_queryset(self):
        queryset = Fine.objects.select_related(
            "member__user", "loan__physical_item__resource", "processed_by"
        ).all()
        params = self.request.query_params
        payment_status = params.get("payment_status")
        if payment_status in Fine.PaymentStatus.values:
            queryset = queryset.filter(payment_status=payment_status)
        kind = params.get("kind")
        if kind in Fine.Kind.values:
            queryset = queryset.filter(kind=kind)
        search = params.get("q", "").strip()
        if search:
            queryset = queryset.filter(
                Q(member__first_name__icontains=search)
                | Q(member__last_name__icontains=search)
                | Q(member__member_number__icontains=search)
                | Q(loan__physical_item__resource__title__icontains=search)
                | Q(reason__icontains=search)
            )
        member_id = params.get("member")
        if member_id:
            queryset = queryset.filter(member_id=member_id)
        return queryset.order_by("-created_at", "-id")

    def create(self, request, *args, **kwargs):
        serializer = FineCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        loan = get_object_or_404(
            Loan.objects.select_related("member"), pk=serializer.validated_data["loan"]
        )
        fine = services.record_fine(
            loan,
            amount=serializer.validated_data["amount"],
            reason=serializer.validated_data["reason"],
            kind=serializer.validated_data["kind"],
            actor=request.user,
        )
        return Response(FineSerializer(fine).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        fine = get_object_or_404(Fine, pk=pk)
        return Response(FineSerializer(services.mark_fine_paid(fine, request.user)).data)

    @action(detail=True, methods=["post"])
    def waive(self, request, pk=None):
        serializer = WaiveFineSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        fine = get_object_or_404(Fine, pk=pk)
        return Response(
            FineSerializer(
                services.waive_fine(fine, request.user, serializer.validated_data["reason"])
            ).data
        )


# ---- Dashboards and the member's own view ---------------------------------------


class CirculationDashboardView(StaffCirculationMixin, APIView):
    def get(self, request):
        data = services.circulation_dashboard()
        payload = {
            key: value
            for key, value in data.items()
            if key not in ("recent_returns", "recent_requests")
        }
        payload["recent_returns"] = LoanSerializer(data["recent_returns"], many=True).data
        payload["recent_requests"] = BorrowingRequestSerializer(
            data["recent_requests"], many=True
        ).data
        payload["generated_at"] = data["generated_at"]
        return Response(payload)


class MemberCirculationView(APIView):
    """The signed-in account's own loans, requests and fines. No member id is accepted."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        data = services.member_circulation(request.user)
        response = Response(MemberCirculationSerializer(data).data)
        response["Cache-Control"] = "no-store"
        return response
