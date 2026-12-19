"""Serializers for membership plans, requests and subscriptions (ILMDAS-553, 554)."""

from __future__ import annotations

from rest_framework import serializers

from apps.accounts.serializers import ContactVisibilitySerializerMixin
from apps.catalogue.models import Resource
from apps.core.redaction import validate_no_card_number
from apps.core.serializers import RejectCardDataMixin

from .models import (
    Member,
    MemberCategory,
    MembershipDocument,
    MembershipPlan,
    MembershipRequest,
    MembershipSubscription,
    MemberStatus,
)

PLAN_PUBLIC_FIELDS = [
    "id",
    "name",
    "slug",
    "category",
    "category_name",
    "description",
    "price",
    "currency",
    "price_display",
    "duration_months",
    "loan_limit",
    "loan_period_days",
    "fine_per_day",
    "maximum_fine",
    "restricted_archive_access",
    "benefits",
    "requires_documents",
    "covered_subjects",
    "covered_subject_labels",
    "is_free",
]

SUBJECT_LABELS = dict(Resource.Category.choices)


def subject_labels() -> dict[str, str]:
    from apps.catalogue.taxonomy import category_options

    labels = dict(SUBJECT_LABELS)
    try:
        rows = category_options()
    except RuntimeError:
        return labels
    for row in rows:
        labels[row["value"]] = row["label"]
    return labels


def subject_choices() -> list[tuple[str, str]]:
    return list(subject_labels().items())


class SubjectsField(serializers.MultipleChoiceField):
    """Book subjects a plan opens (ILMDAS-547), kept as a sorted list."""

    def __init__(self, **kwargs):
        # The legacy vocabulary is the static DRF choice list; configured custom
        # codes are checked dynamically at request time (never at import time).
        super().__init__(choices=Resource.Category.choices, **kwargs)

    def to_internal_value(self, data):
        from apps.catalogue.taxonomy import known_category_codes

        allowed = known_category_codes()
        unknown = sorted(set(data) - allowed)
        if unknown:
            raise serializers.ValidationError(f"Unknown book subjects: {unknown}.")
        return sorted(data)

    def to_representation(self, value):
        return sorted(value or [])


class PlanSubjectsMixin(serializers.Serializer):
    covered_subject_labels = serializers.SerializerMethodField()
    is_free = serializers.BooleanField(read_only=True)

    def get_covered_subject_labels(self, plan: MembershipPlan) -> list[str]:
        labels = subject_labels()
        return [labels.get(code, code) for code in sorted(plan.covered_subjects or [])]


# ---- Reference data: member categories and statuses (ILMDAS-33) ----


class MemberCategorySerializer(serializers.ModelSerializer):
    """A member category. ``code`` is fixed once created; retire with ``is_active``."""

    class Meta:
        model = MemberCategory
        fields = ["id", "code", "name", "description", "is_active", "sort_order"]
        read_only_fields = ["id"]

    def validate_code(self, value: str) -> str:
        if self.instance is not None and value != self.instance.code:
            raise serializers.ValidationError("A category's code can't be changed.")
        return value

    def validate_is_active(self, value: bool) -> bool:
        # A paid request in a retired category could never be approved.
        if self.instance is not None and self.instance.is_active and not value:
            in_progress = MembershipRequest.objects.filter(
                plan__category=self.instance, status__in=MembershipRequest.OPEN_STATUSES
            ).count()
            if in_progress:
                raise serializers.ValidationError(
                    f"{in_progress} membership request(s) in this category are in progress. "
                    "Approve or reject them before retiring it."
                )
        return value


class MemberStatusSerializer(serializers.ModelSerializer):
    """A member status. System statuses keep their code, meaning and active state."""

    class Meta:
        model = MemberStatus
        fields = [
            "id",
            "code",
            "name",
            "description",
            "counts_as_active",
            "is_active",
            "is_system",
            "sort_order",
        ]
        read_only_fields = ["id", "is_system"]

    def validate_code(self, value: str) -> str:
        if self.instance is not None and value != self.instance.code:
            raise serializers.ValidationError("A status's code can't be changed.")
        return value

    def validate(self, attrs: dict) -> dict:
        instance = self.instance
        if instance is not None and instance.is_system:
            errors = {}
            if attrs.get("is_active", True) is False:
                errors["is_active"] = ["A system status can't be retired."]
            if (
                "counts_as_active" in attrs
                and attrs["counts_as_active"] != instance.counts_as_active
            ):
                errors["counts_as_active"] = ["A system status's meaning can't be changed."]
            if errors:
                raise serializers.ValidationError(errors)
        return attrs


class PublicPlanSerializer(PlanSubjectsMixin, serializers.ModelSerializer):
    """What guests see: active plans with their prices, benefits and book subjects."""

    price_display = serializers.CharField(read_only=True)
    covered_subjects = SubjectsField(read_only=True)
    category = serializers.CharField(source="category.code", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = MembershipPlan
        fields = PLAN_PUBLIC_FIELDS
        read_only_fields = PLAN_PUBLIC_FIELDS


class PlanManageSerializer(PlanSubjectsMixin, serializers.ModelSerializer):
    """Staff create, edit and retire plans. Each plan belongs to a member category and
    opens the members-only books in its subjects (ILMDAS-547)."""

    price_display = serializers.CharField(read_only=True)
    covered_subjects = SubjectsField(required=False)
    category = serializers.SlugRelatedField(
        slug_field="code", queryset=MemberCategory.objects.all()
    )
    category_name = serializers.CharField(source="category.name", read_only=True)
    category_is_active = serializers.BooleanField(source="category.is_active", read_only=True)

    class Meta:
        model = MembershipPlan
        fields = [
            *PLAN_PUBLIC_FIELDS,
            "category_is_active",
            "is_active",
            "sort_order",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "price_display", "category_name", "created_at", "updated_at"]

    def validate_category(self, value: MemberCategory) -> MemberCategory:
        # A plan already in a category that was retired later may still be edited.
        unchanged = self.instance is not None and self.instance.category_id == value.pk
        if not value.is_active and not unchanged:
            raise serializers.ValidationError("This member category is retired.")
        return value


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


class RequestApplicantSerializer(ContactVisibilitySerializerMixin, serializers.Serializer):
    """The applicant on a staff request. Contact fields are masked for roles that
    are not authorized to see them (ILMDAS-36)."""

    contact_fields = ("email", "first_name", "last_name")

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


class RecordPaymentSerializer(RejectCardDataMixin, serializers.Serializer):
    method = serializers.ChoiceField(choices=MembershipRequest.PaymentMethod.choices)
    # A receipt or transaction reference, never a card number (ILMDAS-67).
    reference = serializers.CharField(max_length=128, validators=[validate_no_card_number])


class RejectSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=2000)


# ---- Member register (ILMDAS-32) ----


class MemberSerializer(serializers.ModelSerializer):
    """Read and update a member. Identifiers, category and account are server-owned.

    The category follows the member's approved subscription, and the account is the
    one that subscribed, so staff edit only the profile and the status here.
    """

    category = serializers.CharField(source="category.code", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    status_name = serializers.CharField(source="status.name", read_only=True)
    is_active_member = serializers.BooleanField(read_only=True)
    status = serializers.SlugRelatedField(slug_field="code", queryset=MemberStatus.objects.all())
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
            "status_name",
            "is_active_member",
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

    def validate_status(self, value: MemberStatus) -> MemberStatus:
        # A member keeps a status retired after it was given; a new one must be in use.
        unchanged = self.instance is not None and self.instance.status_id == value.code
        if not value.is_active and not unchanged:
            raise serializers.ValidationError("This member status is retired.")
        return value


class MemberSelfSerializer(serializers.ModelSerializer):
    """A member's own record, shown on their profile (ILMDAS-35). Read-only.

    Identity fields are kept by staff and the identifiers by the server, so nothing
    here can be changed by the member.
    """

    category = serializers.CharField(source="category.code", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    status_name = serializers.CharField(source="status.name", read_only=True)
    is_active_member = serializers.BooleanField(read_only=True)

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
            "status_name",
            "is_active_member",
            "created_at",
        ]
        read_only_fields = fields


class MemberListSerializer(ContactVisibilitySerializerMixin, serializers.ModelSerializer):
    """A member in the staff register (ILMDAS-32, ILMDAS-36).

    Contact details use the same centralized rules as every other endpoint:
    librarians and administrators see full values, while other staff roles see
    masked values. Names stay visible so the register remains usable; the member's
    account supplies ownership for the resolver.
    """

    category = serializers.CharField(source="category.code", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    status_name = serializers.CharField(source="status.name", read_only=True)
    is_active_member = serializers.BooleanField(read_only=True)
    user = serializers.PrimaryKeyRelatedField(read_only=True)
    contact_fields = ("email", "phone")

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
            "status_name",
            "is_active_member",
            "user",
            "created_at",
        ]
        read_only_fields = fields

    def contact_owner(self, obj: Member):
        return obj.user
