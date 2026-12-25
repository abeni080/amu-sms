from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    # Authentication
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("password-reset/", views.password_reset_request_view, name="password_reset_request"),
    path(
        "password-reset/<str:token>/",
        views.password_reset_confirm_view,
        name="password_reset_confirm",
    ),
    # Self-service profile & sessions
    path("profile/", views.profile_view, name="profile"),
    path("change-password/", views.change_password_view, name="change_password"),
    path("sessions/<int:session_id>/revoke/", views.revoke_session_view, name="revoke_session"),
    path("sessions/revoke-others/", views.revoke_other_sessions_view, name="revoke_other_sessions"),
    # User Management (RBAC: users.manage)
    path("users/", views.user_list_view, name="user_list"),
    path("users/create/", views.user_create_view, name="user_create"),
    path("users/<int:user_id>/", views.user_detail_view, name="user_detail"),
    path("users/<int:user_id>/edit/", views.user_edit_view, name="user_edit"),
    path("users/<int:user_id>/avatar/", views.user_avatar_view, name="user_avatar"),
    path("users/<int:user_id>/toggle-active/", views.user_toggle_active_view, name="user_toggle_active"),
    # Role & Permission Management (RBAC: roles.manage)
    path("roles/", views.role_list_view, name="role_list"),
    path("roles/<int:role_id>/permissions/", views.role_permissions_view, name="role_permissions"),
    # Security Audit Logs (RBAC: audit.view)
    path("audit-logs/", views.audit_log_list_view, name="audit_logs"),
]
