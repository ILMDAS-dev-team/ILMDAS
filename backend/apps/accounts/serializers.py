"""Serializers for accounts: RBAC roles and authentication."""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.accounts.constants import ROLE_GUEST, ROLE_MEMBER, STAFF_ROLE_CODES
from apps.accounts.contact_visibility import (
    CONTACT_FIELDS,
    ContactVisibility,
    apply_contact_visibility,
    request_contact_visibility,
)
from apps.accounts.models import Role, UserRole
from apps.accounts.password_reset import find_password_reset_token

User = get_user_model()


class ContactVisibilitySerializerMixin:
    """Apply the centralized contact-data rules to a serializer's output (ILMDAS-36).

    The visibility is derived from the authenticated request and the record being
    serialized, never from client input. Views must pass ``context={"request": request}``
    so the caller's real identity and roles are used.
    """

    contact_fields: tuple[str, ...] = CONTACT_FIELDS

    def contact_owner(self, instance):
        """The account whose contact data the record carries.

        Most serializers serialize a ``User`` directly, but a ``Member`` record keeps
        the contact fields and points at its account. Override this to resolve
        ownership correctly for those records.
        """
        return instance

    def to_representation(self, instance):
        data = super().to_representation(instance)
        visibility = request_contact_visibility(
            self.context.get("request"), self.contact_owner(instance)
        )
        return apply_contact_visibility(data, visibility, self.contact_fields)


# RBAC Role Serializers (ILMDAS-204, ILMDAS-205)


class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ["id", "name", "code", "description", "created_at"]
        read_only_fields = ["id", "created_at"]


class UserRoleSerializer(serializers.ModelSerializer):
    role_code = serializers.SlugRelatedField(
        slug_field="code",
        queryset=Role.objects.all(),
        source="role",
        write_only=True,
    )
    role = RoleSerializer(read_only=True)
    username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = UserRole
        fields = ["id", "username", "role", "role_code", "assigned_at", "assigned_by"]
        read_only_fields = ["id", "role", "assigned_at", "assigned_by"]


class AssignRoleSerializer(serializers.Serializer):
    role_code = serializers.SlugField(max_length=50)

    def validate_role_code(self, value):
        # Membership comes only from an approved subscription, and every account gets
        # guest when it is created, so neither role can be granted by hand (ILMDAS-32).
        if value == ROLE_MEMBER:
            raise serializers.ValidationError(
                "Membership comes from an approved subscription and can't be assigned by hand."
            )
        if value == ROLE_GUEST:
            raise serializers.ValidationError(
                "Every account gets the guest role when it is created; it can't be assigned by hand."
            )
        if not Role.objects.filter(code=value).exists():
            raise serializers.ValidationError(f"Role with code '{value}' does not exist.")
        return value


def role_list(user) -> list[dict[str, str]]:
    """The user's roles as [{code, name}], the shape the frontend's AuthUser.roles expects."""
    return [
        {"code": ur.role.code, "name": ur.role.name}
        for ur in user.user_roles.select_related("role").all()
    ]


class UserSummarySerializer(ContactVisibilitySerializerMixin, serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "email", "roles"]

    def get_roles(self, obj):
        return role_list(obj)


class StaffAccountSerializer(ContactVisibilitySerializerMixin, serializers.ModelSerializer):
    """Serializer for staff accounts list and staff account management."""

    roles = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "status",
            "roles",
            "created_at",
        ]

    def get_roles(self, obj):
        return role_list(obj)


class StaffAccountUpdateSerializer(serializers.ModelSerializer):
    """Editable profile fields of an existing staff account.

    Username is deliberately read-only: it identifies the account and changing it
    would break the invite links and audit trail. Every other supported profile field
    can be edited by a system administrator.
    """

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]
        extra_kwargs = {
            "first_name": {"required": True, "allow_blank": False},
            "last_name": {"required": False, "allow_blank": True},
            "email": {"required": True, "allow_blank": False},
        }

    def validate_email(self, value: str) -> str:
        email = value.strip()
        matches = User.objects.filter(email__iexact=email)
        if self.instance is not None:
            matches = matches.exclude(pk=self.instance.pk)
        if matches.exists():
            raise serializers.ValidationError("Another account already uses this email address.")
        return email


# Authentication Serializers (custom User model)


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)


# Password reset serializers (ILMDAS-30 / FR-SEC-002, FR-SEC-004)


class PasswordResetRequestSerializer(serializers.Serializer):
    """Ask for a reset link. The response is the same for known and unknown addresses."""

    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    """Redeem a one-time link and choose a new password."""

    uid = serializers.CharField(max_length=64)
    token = serializers.CharField(max_length=128, trim_whitespace=False)
    new_password = serializers.CharField(
        max_length=128,
        trim_whitespace=False,
        write_only=True,
    )

    def validate(self, attrs):
        reset_token = find_password_reset_token(attrs["uid"], attrs["token"])
        if reset_token is None:
            raise serializers.ValidationError(
                {"token": ["This reset link is invalid or has expired. Request a new one."]}
            )
        _validate_new_password(attrs["new_password"], reset_token.user)
        attrs["reset_token"] = reset_token
        return attrs


class PasswordChangeSerializer(serializers.Serializer):
    """Change a known password after proving the current one."""

    current_password = serializers.CharField(
        max_length=128,
        trim_whitespace=False,
        write_only=True,
    )
    new_password = serializers.CharField(
        max_length=128,
        trim_whitespace=False,
        write_only=True,
    )

    def validate(self, attrs):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            raise serializers.ValidationError(
                {"current_password": ["Sign in to change your password."]}
            )

        if not user.check_password(attrs["current_password"]):
            raise serializers.ValidationError(
                {"current_password": ["Current password is not correct."]}
            )
        if attrs["current_password"] == attrs["new_password"]:
            raise serializers.ValidationError(
                {"new_password": ["Choose a password different from your current one."]}
            )

        _validate_new_password(attrs["new_password"], user)
        return attrs


def _validate_new_password(password: str, user) -> None:
    try:
        validate_password(password, user=user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError({"new_password": list(exc.messages)}) from exc


class UserProfileSerializer(ContactVisibilitySerializerMixin, serializers.ModelSerializer):
    isStaff = serializers.BooleanField(source="is_library_staff", read_only=True)
    isAdministrator = serializers.BooleanField(source="is_administrator", read_only=True)
    isArchivist = serializers.BooleanField(source="is_archivist", read_only=True)
    roles = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "status",
            "roles",
            "created_at",
            "last_login",
            "isStaff",
            "isAdministrator",
            "isArchivist",
        ]

    def get_roles(self, obj):
        return role_list(obj)


class MemberDetailSerializer(ContactVisibilitySerializerMixin, serializers.ModelSerializer):
    """A member's profile for the member directory (ILMDAS-36).

    Contact fields follow the centralized rules: full for the member themselves and
    for authorized staff, masked for everyone else. ``status`` and ``roles`` are
    directory metadata for the same audience, so other members don't see another
    member's account state or role list.
    """

    roles = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "email", "first_name", "last_name", "status", "roles"]
        read_only_fields = fields

    def to_representation(self, instance):
        data = super().to_representation(instance)
        visibility = request_contact_visibility(self.context.get("request"), instance)
        if visibility != ContactVisibility.FULL:
            data.pop("status", None)
            data.pop("roles", None)
        return data

    def get_roles(self, obj):
        return role_list(obj)


# Registration Serializers (ILMDAS-551, ILMDAS-552)

# One message for a taken username or email, so the API does not say which one exists.
DUPLICATE_ACCOUNT_MESSAGE = (
    "An account cannot be created with these details. "
    "If you already have an account, sign in instead."
)


def account_details_taken(username: str, email: str) -> bool:
    return (
        User.objects.filter(username__iexact=username).exists()
        or User.objects.filter(email__iexact=email).exists()
    )


def check_password_strength(password: str, **user_fields: str) -> None:
    """Run the configured password validators, comparing against the account details."""
    try:
        validate_password(password, user=User(**user_fields))
    except DjangoValidationError as exc:
        raise serializers.ValidationError({"password": list(exc.messages)}) from exc


class StaffAccountCreateSerializer(serializers.Serializer):
    """A system administrator registers a staff account (ILMDAS-551)."""

    username = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    roles = serializers.ListField(
        child=serializers.ChoiceField(choices=STAFF_ROLE_CODES),
        allow_empty=False,
    )

    def validate_roles(self, value: list[str]) -> list[str]:
        codes = list(dict.fromkeys(value))  # drop repeats, keep order
        found = set(Role.objects.filter(code__in=codes).values_list("code", flat=True))
        missing = [code for code in codes if code not in found]
        if missing:
            raise serializers.ValidationError(
                f"These roles are not set up in the system: {', '.join(missing)}."
            )
        return codes

    def validate(self, attrs):
        if account_details_taken(attrs["username"], attrs["email"]):
            raise serializers.ValidationError(DUPLICATE_ACCOUNT_MESSAGE)
        return attrs


class RegistrationSerializer(serializers.Serializer):
    """Public self-registration (ILMDAS-552)."""

    username = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    accept_terms = serializers.BooleanField()

    def validate_accept_terms(self, value: bool) -> bool:
        if not value:
            raise serializers.ValidationError("You must accept the terms to register.")
        return value

    def validate(self, attrs):
        if account_details_taken(attrs["username"], attrs["email"]):
            raise serializers.ValidationError(DUPLICATE_ACCOUNT_MESSAGE)
        check_password_strength(
            attrs["password"],
            username=attrs["username"],
            email=attrs["email"],
            first_name=attrs["first_name"],
            last_name=attrs.get("last_name", ""),
        )
        return attrs


class AccountLinkSerializer(serializers.Serializer):
    """The uid and token from an emailed link."""

    uid = serializers.CharField()
    token = serializers.CharField()


class AcceptInviteSerializer(AccountLinkSerializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class ResendVerificationSerializer(serializers.Serializer):
    email = serializers.EmailField()
