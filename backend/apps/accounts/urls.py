"""Authentication routes (ILMDAS-27), served under /api/v1/auth/."""

from django.urls import path

from .views import LoginView, LogoutView, SessionView, UserStatusChangeView

urlpatterns = [
    path("status/<int:user_id>/", UserStatusChangeView.as_view(), name="user-status-change"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("me/", SessionView.as_view(), name="auth-me"),
]
