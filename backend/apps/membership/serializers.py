"""Serializers for membership plans, requests and subscriptions (ILMDAS-553, 554)."""

from __future__ import annotations

from rest_framework import serializers

from .models import (
    Member,
    MembershipDocument,
    MembershipPlan,
    MembershipRequest,
    MembershipSubscription,
)

PLAN_PUBLIC_FIELDS = [
    "id",
    "name",
    "slug",
    "description",
    "price",
    "currency",
    "price_display",
    "duration_months",
    "loan_limit",
    "restricted_archive_access",
    "benefits",
    "requires_documents",
]


class PublicPlanSerializer(serializers.ModelSerializer):
    """What guests see: active plans with their prices and benefits."""

    price_display = serializers.CharField(read_only=True)

    class Meta:
        model = MembershipPlan
        fields = PLAN_PUBLIC_FIELDS
        read_only_fields = PLAN_PUBLIC_FIELDS


class PlanManageSerializer(serializers.ModelSerializer):
    """Staff create, edit and retire plans."""

    price_display = serializers.CharField(read_only=True)

    class Meta:
        model = MembershipPlan
        fields = [*PLAN_PUBLIC_FIELDS, "is_active", "sort_order", "created_at", "updated_at"]
        read_only_fields = ["id", "price_display", "created_at", "updated_at"]


class DocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = MembershipDocument
        fields = ["id", "original_name", "content_type", "size", "uploaded_at", "verified_at"]
        read_only_fields = fields


class MembershipRequestSerializer(serializers.ModelSerializer):
    """A request as its owner sees it."""

    plan = PublicPlanSerializer(read_only=True)
    documents = DocumentSerializer(many=True, read_only=True)

    class Meta:
        model = MembershipRequest
        fields = [
            "id",
            "plan",
            "status",
            "amount",
            "currency",
            "payment_method",
            "payment_reference",
            "paid_at",
            "rejection_reason",
            "decided_at",
            "documents",
            "created_at",
        ]
        read_only_fields = fields


class RequestApplicantSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    email = serializers.EmailField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()


class StaffMembershipRequestSerializer(MembershipRequestSerializer):
    """A request in the staff approval queue, with the applicant."""

    user = RequestApplicantSerializer(read_only=True)

    class Meta(MembershipRequestSerializer.Meta):
        fields = [*MembershipRequestSerializer.Meta.fields, "user"]
        read_only_fields = fields


class SubscriptionSerializer(serializers.ModelSerializer):
    plan = PublicPlanSerializer(read_only=True)

    class Meta:
        model = MembershipSubscription
        fields = ["id", "plan", "starts_at", "ends_at"]
        read_only_fields = fields


class CreateRequestSerializer(serializers.Serializer):
    plan = serializers.SlugRelatedField(slug_field="slug", queryset=MembershipPlan.objects.all())


class RecordPaymentSerializer(serializers.Serializer):
    method = serializers.ChoiceField(choices=MembershipRequest.PaymentMethod.choices)
    reference = serializers.CharField(max_length=128)


class RejectSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=2000)


# ---- Member register (ILMDAS-32) ----


def mask_email(email: str) -> str:
    """Mask a member's email for list views, e.g. ``j***e@example.org``."""
    if not email or "@" not in email:
        return ""
    local, _, domain = email.partition("@")
    if len(local) <= 1:
        masked = "*"
    elif len(local) <= 2:
        masked = f"{local[0]}*"
    else:
        masked = f"{local[0]}{'*' * (len(local) - 2)}{local[-1]}"
    return f"{masked}@{domain}"


def mask_phone(phone: str) -> str:
    """Mask a member's phone number, keeping only the last four characters."""
    value = phone.strip()
    if not value:
        return ""
    if len(value) <= 4:
        return "*" * len(value)
    return f"{'*' * (len(value) - 4)}{value[-4:]}"


class MemberSerializer(serializers.ModelSerializer):
    """Read and update a member. Identifiers, category and account are server-owned.

    The category follows the member's approved subscription, and the account is the
    one that subscribed, so staff edit only the profile and the status here.
    """

    category = serializers.CharField(source="category.slug", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    user = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = Member
        fields = [
            "id",
            "member_number",
            "digital_id",
            "first_name",
            "last_name",
            "email",
            "phone",
            "category",
            "category_name",
            "status",
            "user",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "member_number",
            "digital_id",
            "created_by",
            "created_at",
            "updated_at",
        ]


class MemberSelfSerializer(serializers.ModelSerializer):
    """A member's own record, shown on their profile (ILMDAS-35). Read-only.

    Identity fields are kept by staff and the identifiers by the server, so nothing
    here can be changed by the member.
    """

    category = serializers.CharField(source="category.slug", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = Member
        fields = [
            "member_number",
            "digital_id",
            "first_name",
            "last_name",
            "email",
            "phone",
            "category",
            "category_name",
            "status",
            "created_at",
        ]
        read_only_fields = fields


class MemberListSerializer(serializers.ModelSerializer):
    """A member in the staff register. Contact details are masked in list views."""

    category = serializers.CharField(source="category.slug", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    user = serializers.PrimaryKeyRelatedField(read_only=True)
    email = serializers.SerializerMethodField()
    phone = serializers.SerializerMethodField()

    class Meta:
        model = Member
        fields = [
            "id",
            "member_number",
            "digital_id",
            "first_name",
            "last_name",
            "email",
            "phone",
            "category",
            "category_name",
            "status",
            "user",
            "created_at",
        ]
        read_only_fields = fields

    def get_email(self, obj: Member) -> str:
        return mask_email(obj.email)

    def get_phone(self, obj: Member) -> str:
        return mask_phone(obj.phone)
