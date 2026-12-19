"""Serializers for physical copies, borrowing requests, loans and fines."""

from __future__ import annotations

from decimal import Decimal

from rest_framework import serializers

from apps.catalogue.models import Resource

from .models import BorrowingRequest, Fine, Loan, PhysicalItem


def _display_name(member) -> str:
    full = f"{member.first_name} {member.last_name}".strip()
    return full or member.member_number


class PhysicalItemSerializer(serializers.ModelSerializer):
    """One physical copy, with the bibliographic details a scanner screen needs."""

    resource_title = serializers.CharField(source="resource.title", read_only=True)
    resource_creator = serializers.CharField(source="resource.creator", read_only=True)
    resource_identifier = serializers.CharField(source="resource.identifier", read_only=True)
    resource_type = serializers.CharField(source="resource.resource_type", read_only=True)
    resource_has_cover = serializers.BooleanField(source="resource.has_cover", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    location = serializers.CharField(read_only=True)

    class Meta:
        model = PhysicalItem
        fields = [
            "id",
            "barcode",
            "resource",
            "resource_title",
            "resource_creator",
            "resource_identifier",
            "resource_type",
            "resource_has_cover",
            "call_number",
            "location_room",
            "location_shelf",
            "location",
            "status",
            "status_label",
            "loanable",
            "circulation_eligible",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class PhysicalItemCreateSerializer(serializers.ModelSerializer):
    """Create one physical copy; barcode and identifier fields are server-owned."""

    resource = serializers.PrimaryKeyRelatedField(queryset=Resource.objects.all())
    status = serializers.ChoiceField(
        choices=PhysicalItem.Status.choices, required=False, default=PhysicalItem.Status.AVAILABLE
    )

    class Meta:
        model = PhysicalItem
        fields = [
            "resource",
            "call_number",
            "location_room",
            "location_shelf",
            "status",
            "loanable",
            "circulation_eligible",
        ]


class BorrowingRequestSerializer(serializers.ModelSerializer):
    member_number = serializers.CharField(source="member.member_number", read_only=True)
    member_name = serializers.SerializerMethodField()
    item = PhysicalItemSerializer(source="physical_item", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    processed_by_username = serializers.CharField(
        source="processed_by.username", read_only=True, default=""
    )

    class Meta:
        model = BorrowingRequest
        fields = [
            "id",
            "member",
            "member_number",
            "member_name",
            "physical_item",
            "item",
            "request_date",
            "status",
            "status_label",
            "approved_at",
            "rejected_at",
            "cancelled_at",
            "processed_by",
            "processed_by_username",
            "rejection_reason",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "member",
            "member_number",
            "member_name",
            "item",
            "request_date",
            "status",
            "status_label",
            "approved_at",
            "rejected_at",
            "cancelled_at",
            "processed_by",
            "processed_by_username",
            "rejection_reason",
            "created_at",
            "updated_at",
        ]

    def get_member_name(self, obj: BorrowingRequest) -> str:
        return _display_name(obj.member)


class LoanSerializer(serializers.ModelSerializer):
    member_number = serializers.CharField(source="member.member_number", read_only=True)
    member_name = serializers.SerializerMethodField()
    item = PhysicalItemSerializer(source="physical_item", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    return_condition_label = serializers.CharField(
        source="get_return_condition_display", read_only=True, default=""
    )
    overdue_days = serializers.SerializerMethodField()
    fine_total = serializers.SerializerMethodField()

    class Meta:
        model = Loan
        fields = [
            "id",
            "member",
            "member_number",
            "member_name",
            "physical_item",
            "item",
            "borrowing_request",
            "borrowing_date",
            "due_date",
            "actual_return_date",
            "status",
            "status_label",
            "approved_by",
            "return_processed_by",
            "return_condition",
            "return_condition_label",
            "return_notes",
            "overdue_days",
            "fine_total",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_member_name(self, obj: Loan) -> str:
        return _display_name(obj.member)

    def get_overdue_days(self, obj: Loan) -> int:
        return obj.overdue_days()

    def get_fine_total(self, obj: Loan) -> str:
        total = sum(
            (fine.amount for fine in obj.fines.all()),
            Decimal("0.00"),
        )
        return f"{total:.2f}"


class FineSerializer(serializers.ModelSerializer):
    member_number = serializers.CharField(source="member.member_number", read_only=True)
    member_name = serializers.SerializerMethodField()
    item = PhysicalItemSerializer(source="loan.physical_item", read_only=True)
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    status_label = serializers.CharField(source="get_payment_status_display", read_only=True)
    processed_by_username = serializers.CharField(
        source="processed_by.username", read_only=True, default=""
    )

    class Meta:
        model = Fine
        fields = [
            "id",
            "loan",
            "member",
            "member_number",
            "member_name",
            "item",
            "amount",
            "reason",
            "kind",
            "kind_label",
            "days_overdue",
            "created_at",
            "payment_status",
            "status_label",
            "paid_at",
            "waived_at",
            "waived_reason",
            "processed_by",
            "processed_by_username",
        ]
        read_only_fields = fields

    def get_member_name(self, obj: Fine) -> str:
        return _display_name(obj.member)


class RejectRequestSerializer(serializers.Serializer):
    reason = serializers.CharField(allow_blank=False, trim_whitespace=True)


class ReturnConfirmSerializer(serializers.Serializer):
    barcode = serializers.CharField(allow_blank=False, trim_whitespace=True)
    condition = serializers.ChoiceField(
        choices=Loan.ReturnCondition.choices, default=Loan.ReturnCondition.GOOD
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class FineCreateSerializer(serializers.Serializer):
    loan = serializers.IntegerField(min_value=1)
    amount = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"))
    reason = serializers.CharField(allow_blank=False, trim_whitespace=True)
    kind = serializers.ChoiceField(choices=Fine.Kind.choices, default=Fine.Kind.OTHER)


class WaiveFineSerializer(serializers.Serializer):
    reason = serializers.CharField(allow_blank=False, trim_whitespace=True)


class ReturnPreviewSerializer(serializers.Serializer):
    """Read-only representation of a return-desk lookup."""

    item = PhysicalItemSerializer(read_only=True)
    loan = LoanSerializer(read_only=True)
    member_number = serializers.CharField(source="member.member_number", read_only=True)
    member_name = serializers.SerializerMethodField()
    overdue_days = serializers.IntegerField(read_only=True)
    fine_due = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    unpaid_fines = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    existing_fine = serializers.SerializerMethodField()

    def get_member_name(self, obj) -> str:
        return _display_name(obj["member"])

    def get_existing_fine(self, obj):
        fine = obj.get("existing_fine")
        return FineSerializer(fine).data if fine is not None else None


class MemberCirculationSerializer(serializers.Serializer):
    """The signed-in member's own circulation view."""

    eligibility = serializers.DictField(read_only=True)
    active_loans = LoanSerializer(many=True, read_only=True)
    loan_history = LoanSerializer(many=True, read_only=True)
    pending_requests = BorrowingRequestSerializer(many=True, read_only=True)
    request_history = BorrowingRequestSerializer(many=True, read_only=True)
    unpaid_fines = FineSerializer(many=True, read_only=True)
    fine_history = FineSerializer(many=True, read_only=True)
