"""RBAC routes (ILMDAS-204, ILMDAS-205), served under /api/v1/."""

from django.urls import path

from .views import (
    CurrentUserRolesView,
    MemberDetailView,
    MemberListView,
    RoleListView,
    StaffAccountCreateView,
    StaffAccountDetailView,
    StaffInviteResendView,
    UserListView,
    UserRoleAssignView,
    UserRoleRemoveView,
)

urlpatterns = [
    path("roles/", RoleListView.as_view(), name="role-list"),
    path("users/", UserListView.as_view(), name="user-list"),
    path("users/staff/", StaffAccountCreateView.as_view(), name="staff-account-create"),
    path(
        "users/<int:user_id>/",
        StaffAccountDetailView.as_view(),
        name="staff-account-detail",
    ),
    path(
        "users/<int:user_id>/invite/resend/",
        StaffInviteResendView.as_view(),
        name="staff-invite-resend",
    ),
    path("users/me/roles/", CurrentUserRolesView.as_view(), name="current-user-roles"),
    path("members/", MemberListView.as_view(), name="member-list"),
    path("members/<int:user_id>/", MemberDetailView.as_view(), name="member-detail"),
    path(
        "users/<int:user_id>/roles/",
        UserRoleAssignView.as_view(),
        name="user-role-assign",
    ),
    path(
        "users/<int:user_id>/roles/<str:role_code>/",
        UserRoleRemoveView.as_view(),
        name="user-role-remove",
    ),
]
