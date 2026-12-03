"""Accounts API views: role listing, user-role assignment, current-user roles, and authentication."""

from __future__ import annotations

import logging
from contextlib import contextmanager

from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.sessions.models import Session
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import Http404
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import APIView

from apps.accounts.constants import ROLE_SYSTEM_ADMINISTRATOR
from apps.accounts.emails import send_email_verification, send_staff_invite
from apps.accounts.models import Role, UserAccountStatus, UserRole
from apps.accounts.permissions import HasRole
from apps.accounts.serializers import (
    DUPLICATE_ACCOUNT_MESSAGE,
    AcceptInviteSerializer,
    AccountLinkSerializer,
    AssignRoleSerializer,
    LoginSerializer,
    RegistrationSerializer,
    ResendVerificationSerializer,
    RoleSerializer,
    StaffAccountCreateSerializer,
    UserProfileSerializer,
    UserSummarySerializer,
    check_password_strength,
)
from apps.accounts.tokens import (
    email_verification_tokens,
    pending_user_from_link,
    staff_invite_tokens,
)
from apps.audit.models import AuditOutcome, record_audit_event
from apps.core.exceptions import Conflict, InvalidCredentials, ServiceUnavailable

from .throttling import LoginRateThrottle, RegistrationRateThrottle

logger = logging.getLogger(__name__)

User = get_user_model()


# RBAC Views (ILMDAS-204, ILMDAS-205)


class RoleListView(APIView):
    """List all available roles. System Administrator only."""

    permission_classes = [IsAuthenticated, HasRole]
    required_role = ROLE_SYSTEM_ADMINISTRATOR

    def get(self, request):
        roles = Role.objects.all().order_by("name")
        serializer = RoleSerializer(roles, many=True)
        return Response(serializer.data)


class UserListView(APIView):
    """List all users with their assigned roles. System Administrator only."""

    permission_classes = [IsAuthenticated, HasRole]
    required_role = ROLE_SYSTEM_ADMINISTRATOR

    def get(self, request):
        users = User.objects.all().order_by("username")
        serializer = UserSummarySerializer(users, many=True)
        return Response(serializer.data)


class CurrentUserRolesView(APIView):
    """Return the authenticated user's own roles."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = UserSummarySerializer(request.user)
        return Response(serializer.data)


class UserRoleAssignView(APIView):
    """Assign a role to a user. System Administrator only."""

    permission_classes = [IsAuthenticated, HasRole]
    required_role = ROLE_SYSTEM_ADMINISTRATOR

    def post(self, request, user_id):
        target_user = get_object_or_404(User, pk=user_id)
        serializer = AssignRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        role_code = serializer.validated_data["role_code"]
        role = get_object_or_404(Role, code=role_code)

        _, created = UserRole.objects.get_or_create(
            user=target_user,
            role=role,
            defaults={"assigned_by": request.user},
        )
        if not created:
            return Response(
                {"detail": f"User already has role '{role_code}'."},
                status=status.HTTP_409_CONFLICT,
            )

        # Audit trail for role assignment
        record_audit_event(
            action="role.assigned",
            actor=request.user,
            object_type="UserRole",
            object_id=str(target_user.id),
            details={
                "target_user": target_user.username,
                "role_code": role_code,
                "role_name": role.name,
            },
            request=request,
        )

        return Response(
            {"detail": f"Role '{role_code}' assigned to user '{target_user.username}'."},
            status=status.HTTP_201_CREATED,
        )


class UserRoleRemoveView(APIView):
    """Remove a role from a user. System Administrator only."""

    permission_classes = [IsAuthenticated, HasRole]
    required_role = ROLE_SYSTEM_ADMINISTRATOR

    def delete(self, request, user_id, role_code):
        target_user = get_object_or_404(User, pk=user_id)
        role = get_object_or_404(Role, code=role_code)
        assignment = UserRole.objects.filter(user=target_user, role=role)

        if assignment.exists():
            # SRS: every active account holds one or more roles.
            if not target_user.user_roles.exclude(role=role).exists():
                raise Conflict("A user must keep at least one role.")
            if role.code == ROLE_SYSTEM_ADMINISTRATOR:
                # Keep someone able to manage roles: no self-removal, no removing the last admin.
                if target_user.pk == request.user.pk:
                    raise Conflict("You cannot remove your own administrator role.")
                if not UserRole.objects.filter(role=role).exclude(user=target_user).exists():
                    raise Conflict("At least one system administrator must remain.")

        deleted, _ = assignment.delete()
        if not deleted:
            return Response(
                {"detail": f"User does not have role '{role_code}'."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Audit trail for role revocation
        record_audit_event(
            action="role.revoked",
            actor=request.user,
            object_type="UserRole",
            object_id=str(target_user.id),
            details={
                "target_user": target_user.username,
                "role_code": role_code,
                "role_name": role.name,
            },
            request=request,
        )

        return Response(
            {"detail": f"Role '{role_code}' removed from user '{target_user.username}'."},
            status=status.HTTP_200_OK,
        )


# Authentication Views


class CsrfCookieView(APIView):
    """Issue a CSRF cookie for browser clients before login."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    # Not throttled: every sign-in and form fetches a token first, so the 100/day
    # anonymous limit would block logins with "CSRF token missing". Login has its own limit.
    throttle_classes: list = []

    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        return Response({"csrfToken": get_token(request)})


def _login_username(identifier: str) -> str:
    """The sign-in form accepts an email or a username; Django authenticates by username.

    An email that belongs to exactly one account signs in as that account. Anything
    else is passed through unchanged, so unknown emails fail like unknown usernames.
    """
    if "@" not in identifier or User.objects.filter(username=identifier).exists():
        return identifier
    matches = list(
        User.objects.filter(email__iexact=identifier).values_list("username", flat=True)[:2]
    )
    return matches[0] if len(matches) == 1 else identifier


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LoginRateThrottle]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        # DRF only checks CSRF for already-authenticated sessions, so an anonymous
        # login POST would skip it. Enforce it here (403 through the shared error contract).
        SessionAuthentication().enforce_csrf(request)

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        username = serializer.validated_data["username"]
        password = serializer.validated_data["password"]

        user = authenticate(request, username=_login_username(username), password=password)
        if user is None:
            record_audit_event(
                action="auth.login.failed",
                actor=username,
                object_type="user",
                object_id=username,
                request=request,
                outcome=AuditOutcome.FAILURE,
            )
            raise InvalidCredentials()

        login(request, user)
        record_audit_event(
            action="auth.login",
            actor=user,
            object_type="user",
            object_id=str(user.id),
            request=request,
        )
        data = UserProfileSerializer(user).data
        data["authenticated"] = True
        return Response(data)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        record_audit_event(
            action="auth.logout",
            actor=request.user,
            object_type="user",
            object_id=str(request.user.id),
            request=request,
        )
        logout(request)
        return Response({"status": "logged_out", "authenticated": False})


class SessionView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        data = UserProfileSerializer(request.user).data
        data["authenticated"] = True
        return Response(data)


DISABLING_ACTIONS = {"suspend", "deactivate"}
STATUS_PAST_TENSE = {
    "activate": "activated",
    "suspend": "suspended",
    "deactivate": "deactivated",
}


def _revoke_user_sessions(user_id: int) -> None:
    """Delete all active database sessions belonging to ``user_id``."""
    target_id = str(user_id)
    keys_to_delete = [
        session.session_key
        for session in Session.objects.filter(expire_date__gte=timezone.now()).iterator()
        if session.get_decoded().get("_auth_user_id") == target_id
    ]
    if keys_to_delete:
        Session.objects.filter(session_key__in=keys_to_delete).delete()


class UserStatusChangeView(APIView):
    """Change a user's account status (activate, suspend, deactivate)."""

    permission_classes = [IsAuthenticated, HasRole]
    required_role = ROLE_SYSTEM_ADMINISTRATOR

    def post(self, request, user_id):
        action = request.data.get("action")
        if not isinstance(action, str) or action not in STATUS_PAST_TENSE:
            return Response({"detail": "Invalid action."}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            # Lock the target user and active admins in pk order to avoid races/deadlocks
            # when checking that at least one active system administrator remains.
            active_admin_ids = User.objects.filter(is_active=True).filter(
                Q(is_superuser=True) | Q(user_roles__role__code=ROLE_SYSTEM_ADMINISTRATOR)
            )
            locked_users = list(
                User.objects.select_for_update()
                .filter(Q(pk=user_id) | Q(pk__in=active_admin_ids))
                .order_by("pk")
            )
            target_user = next((u for u in locked_users if u.pk == user_id), None)
            if target_user is None:
                raise Http404("No User matches the given query.")

            if action in DISABLING_ACTIONS and target_user.is_administrator:
                other_active_admins = any(
                    u.pk != target_user.pk and u.is_active for u in locked_users
                )
                if not other_active_admins:
                    raise Conflict("At least one active system administrator must remain.")

            if action == "activate":
                target_user.activate()
            elif action == "suspend":
                target_user.suspend()
            elif action == "deactivate":
                target_user.deactivate()

            if action in DISABLING_ACTIONS:
                _revoke_user_sessions(target_user.pk)

            record_audit_event(
                action=f"account.{action}",
                actor=request.user,
                object_type="user",
                object_id=str(target_user.id),
                details={"target_user": target_user.username, "status": target_user.status},
                request=request,
            )

        return Response(
            {
                "detail": f"User {STATUS_PAST_TENSE[action]} successfully.",
                "status": target_user.status,
            },
            status=status.HTTP_200_OK,
        )


# Registration Views (ILMDAS-551, ILMDAS-552)


@contextmanager
def _duplicate_account_guard():
    """Report a lost race for a username or email as the usual duplicate error.

    The serializer checks first, but two requests can both pass that check; the
    database constraint then rejects the second one.
    """
    try:
        yield
    except IntegrityError:
        raise ValidationError(
            {api_settings.NON_FIELD_ERRORS_KEY: [DUPLICATE_ACCOUNT_MESSAGE]}
        ) from None


def _audit_email_failure(action: str, user, request) -> None:
    record_audit_event(
        action=action,
        actor=request.user if request.user.is_authenticated else user,
        object_type="user",
        object_id=str(user.id),
        details={"target_user": user.username, "email_sent": False},
        request=request,
        outcome=AuditOutcome.FAILURE,
    )


def _send_account_email(send, user, request, action: str) -> bool:
    """Send an account email after the account is saved. Returns whether it went out.

    A delivery failure doesn't undo the account: the person can ask for a new link
    (or an administrator can resend the invite), so the API reports ``email_sent``.
    """
    try:
        send(user)
    except Exception:
        logger.exception("Account email could not be sent to user %s", user.pk)
        _audit_email_failure(action, user, request)
        return False
    return True


class AnonymousCsrfMixin:
    """Enforce CSRF on anonymous POSTs, as LoginView does (DRF skips it otherwise)."""

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)  # type: ignore[misc]
        SessionAuthentication().enforce_csrf(request)


class StaffAccountCreateView(APIView):
    """A system administrator registers a staff account and invites the person (ILMDAS-551).

    The account starts pending with no usable password. The invite link lets the
    staff member set their own password, so the administrator never handles it.
    """

    permission_classes = [IsAuthenticated, HasRole]
    required_role = ROLE_SYSTEM_ADMINISTRATOR

    def post(self, request):
        serializer = StaffAccountCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        with _duplicate_account_guard(), transaction.atomic():
            user = User.objects.create_user(
                username=data["username"],
                email=data["email"],
                password=None,  # unusable until the invite is accepted
                first_name=data.get("first_name", ""),
                last_name=data.get("last_name", ""),
                status=UserAccountStatus.PENDING,
            )
            # The serializer has checked that every requested role exists.
            roles = list(Role.objects.filter(code__in=data["roles"]))
            for role in roles:
                UserRole.objects.get_or_create(
                    user=user, role=role, defaults={"assigned_by": request.user}
                )
            record_audit_event(
                action="account.staff.created",
                actor=request.user,
                object_type="user",
                object_id=str(user.id),
                details={"target_user": user.username, "roles": data["roles"]},
                request=request,
            )
            for role in roles:
                record_audit_event(
                    action="role.assigned",
                    actor=request.user,
                    object_type="UserRole",
                    object_id=str(user.id),
                    details={
                        "target_user": user.username,
                        "role_code": role.code,
                        "role_name": role.name,
                        "via": "staff_registration",
                    },
                    request=request,
                )
        email_sent = _send_account_email(send_staff_invite, user, request, "account.invite")

        body = UserSummarySerializer(user).data
        body["status"] = user.status
        body["email_sent"] = email_sent
        return Response(body, status=status.HTTP_201_CREATED)


class StaffInviteResendView(APIView):
    """Send a new invite link to a staff account that has not been activated yet.

    This is how an administrator recovers when the first invite was lost or could not
    be sent. Self-registered accounts use ``verify-email/resend/`` instead.
    """

    permission_classes = [IsAuthenticated, HasRole]
    required_role = ROLE_SYSTEM_ADMINISTRATOR

    def post(self, request, user_id):
        user = get_object_or_404(User, pk=user_id)
        if user.status != UserAccountStatus.PENDING or user.has_usable_password():
            raise Conflict("Only a staff account that is waiting for its invite can be re-invited.")
        try:
            send_staff_invite(user)
        except Exception as exc:
            logger.exception("Staff invite could not be resent to user %s", user.pk)
            _audit_email_failure("account.invite.resent", user, request)
            raise ServiceUnavailable() from exc
        record_audit_event(
            action="account.invite.resent",
            actor=request.user,
            object_type="user",
            object_id=str(user.id),
            details={"target_user": user.username},
            request=request,
        )
        return Response({"detail": f"A new invite has been sent to '{user.username}'."})


class AcceptInviteView(AnonymousCsrfMixin, APIView):
    """A new staff member sets their password from the invite link (ILMDAS-551)."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [RegistrationRateThrottle]

    def post(self, request):
        serializer = AcceptInviteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = pending_user_from_link(
            serializer.validated_data["uid"],
            serializer.validated_data["token"],
            staff_invite_tokens,
        )
        password = serializer.validated_data["password"]
        check_password_strength(
            password,
            username=user.username,
            email=user.email,
            first_name=user.first_name,
            last_name=user.last_name,
        )
        user.set_password(password)
        user.status = UserAccountStatus.ACTIVE
        user.save()
        record_audit_event(
            action="account.invite.accepted",
            actor=user,
            object_type="user",
            object_id=str(user.id),
            request=request,
        )
        return Response({"detail": "Your password is set. You can now sign in."})


class RegisterView(AnonymousCsrfMixin, APIView):
    """Public self-registration (ILMDAS-552).

    The account is pending, and cannot sign in, until the email address is verified.
    It then becomes an active guest.
    """

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [RegistrationRateThrottle]

    def post(self, request):
        serializer = RegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        with _duplicate_account_guard(), transaction.atomic():
            user = User.objects.create_user(
                username=data["username"],
                email=data["email"],
                password=data["password"],
                first_name=data["first_name"],
                last_name=data.get("last_name", ""),
                status=UserAccountStatus.PENDING,
            )
            record_audit_event(
                action="account.registered",
                actor=user,
                object_type="user",
                object_id=str(user.id),
                request=request,
            )
        email_sent = _send_account_email(
            send_email_verification, user, request, "account.verification_email"
        )
        return Response(
            {
                "detail": (
                    "Check your email for a link to activate your account."
                    if email_sent
                    else "Your account is created, but the activation email could not be "
                    "sent. Ask for a new link."
                ),
                "status": user.status,
                "email_sent": email_sent,
            },
            status=status.HTTP_201_CREATED,
        )


class VerifyEmailView(AnonymousCsrfMixin, APIView):
    """Activate a self-registered account from the emailed link (ILMDAS-552)."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [RegistrationRateThrottle]

    def post(self, request):
        serializer = AccountLinkSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = pending_user_from_link(
            serializer.validated_data["uid"],
            serializer.validated_data["token"],
            email_verification_tokens,
        )
        user.status = UserAccountStatus.ACTIVE
        user.save()
        record_audit_event(
            action="account.email_verified",
            actor=user,
            object_type="user",
            object_id=str(user.id),
            request=request,
        )
        return Response({"detail": "Your email is verified. You can now sign in."})


class ResendVerificationView(AnonymousCsrfMixin, APIView):
    """Send a new verification link. Always answers the same way (ILMDAS-552)."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [RegistrationRateThrottle]

    def post(self, request):
        serializer = ResendVerificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = (
            User.objects.filter(
                email__iexact=serializer.validated_data["email"],
                status=UserAccountStatus.PENDING,
            )
            .order_by("id")
            .first()
        )
        # Staff invites have no usable password; they are resent by an administrator.
        if user is not None and user.has_usable_password():
            send_email_verification(user)
        return Response(
            {"detail": "If a pending account uses this email, a new link has been sent."}
        )
