"""Accounts API views: role listing, user-role assignment, current-user roles, and authentication."""

from __future__ import annotations

import logging
from contextlib import contextmanager, suppress

from django.conf import settings
from django.contrib.auth import (
    authenticate,
    get_user_model,
    login,
    logout,
    update_session_auth_hash,
)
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

from apps.accounts.constants import ROLE_MEMBER, ROLE_SYSTEM_ADMINISTRATOR
from apps.accounts.emails import send_email_verification, send_staff_invite
from apps.accounts.models import Role, UserAccountStatus, UserRole
from apps.accounts.models import User as AccountUser
from apps.accounts.password_reset import (
    complete_password_reset,
    invalidate_password_reset_tokens,
    issue_password_reset_token,
    queue_password_reset_email,
    send_password_reset_email,
)
from apps.accounts.permissions import HasRole
from apps.accounts.serializers import (
    DUPLICATE_ACCOUNT_MESSAGE,
    AcceptInviteSerializer,
    AccountLinkSerializer,
    AssignRoleSerializer,
    LoginSerializer,
    MemberDetailSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegistrationSerializer,
    ResendVerificationSerializer,
    RoleSerializer,
    StaffAccountCreateSerializer,
    StaffAccountSerializer,
    StaffAccountUpdateSerializer,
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
from apps.core.exceptions import (
    AccountNotVerified,
    Conflict,
    InvalidCredentials,
    ServiceUnavailable,
)
from apps.notifications.models import NotificationStatus

from .throttling import (
    LoginRateThrottle,
    PasswordChangeRateThrottle,
    PasswordResetConfirmRateThrottle,
    PasswordResetRateThrottle,
    RegistrationRateThrottle,
)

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
        serializer = StaffAccountSerializer(users, many=True, context={"request": request})
        return Response(serializer.data)


class StaffAccountDetailView(APIView):
    """Read or edit an existing staff account's profile. System Administrator only.

    Only the supported profile fields can change; username, roles and status each
    have their own workflow. Changes are audited so the account history is complete.
    """

    permission_classes = [IsAuthenticated, HasRole]
    required_role = ROLE_SYSTEM_ADMINISTRATOR

    def get(self, request, user_id):
        target_user = get_object_or_404(User, pk=user_id)
        serializer = StaffAccountSerializer(target_user, context={"request": request})
        return Response(serializer.data)

    def patch(self, request, user_id):
        target_user = get_object_or_404(User, pk=user_id)
        serializer = StaffAccountUpdateSerializer(
            target_user,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)

        changed_fields = sorted(serializer.validated_data)
        with transaction.atomic():
            serializer.save()
            record_audit_event(
                action="account.staff.updated",
                actor=request.user,
                object_type="user",
                object_id=str(target_user.id),
                details={
                    "target_user": target_user.username,
                    "fields": changed_fields,
                },
                request=request,
            )

        body = StaffAccountSerializer(target_user, context={"request": request}).data
        return Response(body, status=status.HTTP_200_OK)


class CurrentUserRolesView(APIView):
    """Return the authenticated user's own roles."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = UserSummarySerializer(request.user, context={"request": request})
        return Response(serializer.data)


class MemberListView(APIView):
    """Active member directory (ILMDAS-36).

    Any authenticated caller may list active members and narrow the list with
    ``?search=`` on name, username or email. Contact fields are shown in full only
    to authorized staff (librarian, administrator); every other caller sees masked
    values. The endpoint requires authentication, so contact fields are never part
    of an anonymous response. Pending, suspended, inactive and deactivated accounts
    stay out of the directory until they are active again.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        members = (
            User.objects.filter(
                user_roles__role__code=ROLE_MEMBER,
                status=UserAccountStatus.ACTIVE,
            )
            .distinct()
            .prefetch_related("user_roles__role")
            .order_by("username")
        )
        search = request.query_params.get("search", "").strip()
        if search:
            members = members.filter(
                Q(username__icontains=search)
                | Q(email__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
            )
        serializer = UserSummarySerializer(members, many=True, context={"request": request})
        return Response(serializer.data)


class MemberDetailView(APIView):
    """A member's profile (ILMDAS-36).

    Only member accounts are addressable, so staff and administrator accounts can't
    be discovered or read through this endpoint. The member sees their own full
    contact details, authorized staff see full details, and every other
    authenticated caller sees masked values. Ownership is taken from the
    authenticated account, so changing the id in the URL cannot reveal another
    member's full contact information.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, user_id: int):
        member = get_object_or_404(
            User.objects.filter(user_roles__role__code=ROLE_MEMBER).distinct(),
            pk=user_id,
        )
        serializer = MemberDetailSerializer(member, context={"request": request})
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

        # The member role comes only from an approved subscription and ends with it
        # (expire_memberships), so it is never removed by hand (ILMDAS-32).
        if role.code == ROLE_MEMBER and assignment.exists():
            raise Conflict(
                "This member role comes from a subscription and ends when the subscription expires."
            )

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


def _unverified_account(username: str) -> AccountUser | None:
    """A self-registered account still waiting for its email to be verified (ILMDAS-552).

    Staff invites are pending too but have no usable password; they are left to the
    generic refusal, since the person has no password to sign in with yet.
    """
    user = User.objects.filter(username=username, status=UserAccountStatus.PENDING).first()
    return user if user is not None and user.has_usable_password() else None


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

        login_name = _login_username(username)
        unverified = _unverified_account(login_name)
        if unverified is not None:
            # Django refuses inactive accounts without saying why. Say so only when the
            # password is right, so this never reveals whether an email is registered.
            # One password check either way, as authenticate() does, so timing is alike.
            if unverified.check_password(password):
                record_audit_event(
                    action="auth.login.failed",
                    actor=username,
                    object_type="user",
                    object_id=str(unverified.id),
                    details={"reason": "account_not_verified"},
                    request=request,
                    outcome=AuditOutcome.FAILURE,
                )
                raise AccountNotVerified()
            user = None
        else:
            user = authenticate(request, username=login_name, password=password)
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
        data = UserProfileSerializer(user, context={"request": request}).data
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
        data = UserProfileSerializer(request.user, context={"request": request}).data
        data["authenticated"] = True
        return Response(data)


DISABLING_ACTIONS = {"suspend", "deactivate"}
STATUS_ACTION_RESULT = {
    "activate": UserAccountStatus.ACTIVE,
    "suspend": UserAccountStatus.SUSPENDED,
    "deactivate": UserAccountStatus.DEACTIVATED,
}
STATUS_PAST_TENSE = {
    "activate": "activated",
    "suspend": "suspended",
    "deactivate": "deactivated",
}
# A pending account must finish registration (email verification or invite acceptance),
# so activation starts from a disabled state only.
ACTIVATABLE_STATUSES = {
    UserAccountStatus.INACTIVE,
    UserAccountStatus.SUSPENDED,
    UserAccountStatus.DEACTIVATED,
}


def _revoke_user_sessions(user_id: int) -> None:
    """Delete the user's active database sessions after the status change commits.

    Session payloads are encoded, so rows cannot be filtered by user in SQL. Running
    this after commit keeps the locked user and admin rows from being held during the
    scan.
    """
    target_id = str(user_id)
    keys_to_delete = [
        session.session_key
        for session in Session.objects.filter(expire_date__gte=timezone.now()).iterator(
            chunk_size=2000
        )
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
        if not isinstance(action, str) or action not in STATUS_ACTION_RESULT:
            return Response({"detail": "Invalid action."}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            # Lock the target first. Admin rows are locked only when this action could
            # remove the last active administrator, so ordinary changes do not wait on
            # unrelated admin updates.
            target_user = User.objects.select_for_update().filter(pk=user_id).first()
            if target_user is None:
                raise Http404("No User matches the given query.")

            previous_status = target_user.status
            desired_status = STATUS_ACTION_RESULT[action]

            # An administrator cannot lock themselves out of the workspace they are
            # using. Removing one's own account is always refused, even when another
            # administrator could restore it later.
            if action in DISABLING_ACTIONS and target_user.pk == request.user.pk:
                raise Conflict("You cannot deactivate or suspend your own account.")

            if action == "activate" and previous_status not in ACTIVATABLE_STATUSES:
                raise Conflict("Only a suspended or deactivated account can be activated.")
            if previous_status == desired_status:
                raise Conflict(f"User is already {STATUS_PAST_TENSE[action]}.")

            if (
                action in DISABLING_ACTIONS
                and target_user.is_administrator
                and target_user.is_active
            ):
                # Lock the remaining active admins in pk order before counting, so two
                # admins cannot disable each other at once and leave none.
                other_admin_ids = (
                    User.objects.filter(is_active=True)
                    .filter(
                        Q(is_superuser=True) | Q(user_roles__role__code=ROLE_SYSTEM_ADMINISTRATOR)
                    )
                    .exclude(pk=target_user.pk)
                    .values("pk")
                )
                other_active_admins = list(
                    User.objects.select_for_update().filter(pk__in=other_admin_ids).order_by("pk")
                )
                if not other_active_admins:
                    raise Conflict("At least one active system administrator must remain.")

            if action == "activate":
                target_user.activate()
            elif action == "suspend":
                target_user.suspend()
            else:
                target_user.deactivate()

            if action in DISABLING_ACTIONS:
                user_pk = target_user.pk
                transaction.on_commit(lambda: _revoke_user_sessions(user_pk))

            record_audit_event(
                action=f"account.{action}",
                actor=request.user,
                object_type="user",
                object_id=str(target_user.id),
                details={
                    "target_user": target_user.username,
                    "previous_status": previous_status,
                    "status": target_user.status,
                },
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

        body = UserSummarySerializer(user, context={"request": request}).data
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


GENERIC_RESET_RESPONSE = "If an account exists for that address, a reset link has been sent."
INVALID_RESET_LINK = "This reset link is invalid or has expired. Request a new one."


def _password_reset_response(*, account_exists: bool, delivery: str | None = None) -> Response:
    """Keep the response enumeration-safe unless development explicitly opts in."""
    payload: dict[str, object] = {"detail": GENERIC_RESET_RESPONSE}
    if settings.PASSWORD_RESET_REVEAL_ACCOUNT_EXISTS:
        payload["account_exists"] = account_exists
        if delivery is not None:
            payload["delivery"] = delivery
    return Response(payload)


# Password reset views (ILMDAS-30 / FR-SEC-002, FR-SEC-004)


class PasswordResetRequestView(APIView):
    """Start a reset; development may optionally reveal whether an active account exists."""

    permission_classes = [AllowAny]
    throttle_classes = [PasswordResetRateThrottle]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        # DRF skips CSRF for anonymous requests; enforce it for this public POST too.
        SessionAuthentication().enforce_csrf(request)

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip()

        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user is None or not user.email:
            record_audit_event(
                action="auth.password_reset.requested",
                actor=email,
                object_type="user",
                object_id=email,
                details={"account_found": False},
                request=request,
                outcome=AuditOutcome.FAILURE,
            )
            return _password_reset_response(account_exists=False)

        background = getattr(settings, "NOTIFICATION_EMAIL_BACKGROUND", False)
        if background:
            # Issue the token and send in the worker so the known-address path does
            # the same request-time work as the unknown-address path (ILMDAS-30).
            queue_password_reset_email(user)
            record_audit_event(
                action="auth.password_reset.requested",
                actor=user,
                object_type="user",
                object_id=str(user.id),
                details={"account_found": True, "delivery": "queued"},
                request=request,
                outcome=AuditOutcome.SUCCESS,
            )
            return _password_reset_response(account_exists=True, delivery="queued")

        _token, raw_token = issue_password_reset_token(user)
        message = send_password_reset_email(user, raw_token)
        if message.status != NotificationStatus.SENT:
            # Nothing reached the user, so the link must not stay redeemable.
            invalidate_password_reset_tokens(user)

        delivered = message.status in (NotificationStatus.SENT, NotificationStatus.PENDING)
        record_audit_event(
            action="auth.password_reset.requested",
            actor=user,
            object_type="user",
            object_id=str(user.id),
            details={"account_found": True, "delivery": message.status},
            request=request,
            outcome=(AuditOutcome.SUCCESS if delivered else AuditOutcome.FAILURE),
        )
        return _password_reset_response(
            account_exists=True,
            delivery=message.status.value,
        )


class PasswordResetConfirmView(APIView):
    """Redeem a one-time token and store the new password."""

    permission_classes = [AllowAny]
    throttle_classes = [PasswordResetConfirmRateThrottle]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        SessionAuthentication().enforce_csrf(request)

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        if not serializer.is_valid():
            if "token" in serializer.errors or "uid" in serializer.errors:
                record_audit_event(
                    action="auth.password_reset.failed",
                    object_type="password_reset",
                    details={"reason": "invalid_or_expired_token"},
                    request=request,
                    outcome=AuditOutcome.FAILURE,
                )
            raise ValidationError(serializer.errors)

        reset_token = serializer.validated_data["reset_token"]
        user = complete_password_reset(
            reset_token.pk,
            serializer.validated_data["new_password"],
        )
        if user is None:
            record_audit_event(
                action="auth.password_reset.failed",
                object_type="password_reset",
                details={"reason": "invalid_or_expired_token"},
                request=request,
                outcome=AuditOutcome.FAILURE,
            )
            raise ValidationError({"token": [INVALID_RESET_LINK]})

        record_audit_event(
            action="auth.password_reset.completed",
            actor=user,
            object_type="user",
            object_id=str(user.id),
            details={"via": "reset_link"},
            request=request,
        )
        return Response({"detail": "Your password has been reset. Sign in with your new password."})


class PasswordChangeView(APIView):
    """Change a known password after checking the current one."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [PasswordChangeRateThrottle]

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={"request": request})
        if not serializer.is_valid():
            if "current_password" in serializer.errors:
                record_audit_event(
                    action="auth.password_change.failed",
                    actor=request.user,
                    object_type="user",
                    object_id=str(request.user.id),
                    details={"reason": "current_password_mismatch"},
                    request=request,
                    outcome=AuditOutcome.FAILURE,
                )
            raise ValidationError(serializer.errors)

        user = request.user
        with transaction.atomic():
            user.set_password(serializer.validated_data["new_password"])
            user.save(update_fields=["password", "updated_at"])
            invalidate_password_reset_tokens(user)

        # Keep this session signed in; other sessions are not silently trusted.
        # Session hash update is best-effort: if it fails, the user simply needs
        # to sign in again on this device.
        with suppress(Exception):
            update_session_auth_hash(request, user)
        record_audit_event(
            action="auth.password_changed",
            actor=user,
            object_type="user",
            object_id=str(user.id),
            details={"via": "profile"},
            request=request,
        )
        return Response({"detail": "Your password has been changed."})
