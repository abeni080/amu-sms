"""Authentication, profile, session, user management, RBAC, and audit views."""
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .decorators import permission_required
from .forms import (
    AdminUserCreateForm,
    AdminUserEditForm,
    ForgotPasswordForm,
    LoginForm,
    PasswordChangeSecureForm,
    ProfileUpdateForm,
    ResetPasswordConfirmForm,
    RolePermissionUpdateForm,
)
from .models import AuditLog, Permission, Role, RolePermission, User, UserRole, UserSession
from .services import (
    authenticate_with_lockout,
    create_password_reset_token,
    get_valid_reset_token,
    hash_token,
    log_audit_event,
    record_user_session,
    revoke_all_user_sessions,
    revoke_user_session,
    send_password_reset_email,
)


def login_view(request):
    if request.user.is_authenticated:
        return redirect("core:dashboard")

    form = LoginForm(request.POST or None)
    next_url = request.POST.get("next") or request.GET.get("next") or ""

    if request.method == "POST" and form.is_valid():
        user, error_msg = authenticate_with_lockout(
            request,
            form.cleaned_data["identifier"],
            form.cleaned_data["password"],
        )
        if error_msg:
            form.add_error(None, error_msg)
        elif user:
            login(request, user)
            if form.cleaned_data.get("remember_me"):
                request.session.set_expiry(60 * 60 * 24 * 7)  # 7 days
            else:
                request.session.set_expiry(settings.SESSION_COOKIE_AGE)
            record_user_session(request, user)
            log_audit_event(
                action="auth.login_success",
                user=user,
                request=request,
                entity_type="User",
                entity_id=user.pk,
                description="User signed in.",
            )
            messages.success(request, f"Welcome back, {user.full_display_name}.")

            if user.must_change_password:
                return redirect("accounts:change_password")

            if next_url and url_has_allowed_host_and_scheme(
                next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
            ):
                return redirect(next_url)
            return redirect("core:dashboard")

    return render(
        request,
        "accounts/login.html",
        {"form": form, "next": next_url, "page_title": "Sign In"},
    )


@require_POST
@login_required
def logout_view(request):
    user = request.user
    session_key = request.session.session_key
    if session_key:
        UserSession.objects.filter(
            user=user, session_key_hash=hash_token(session_key), revoked_at__isnull=True
        ).update(revoked_at=timezone.now())

    log_audit_event(
        action="auth.logout",
        user=user,
        request=request,
        entity_type="User",
        entity_id=user.pk,
        description="User signed out.",
    )
    logout(request)
    messages.info(request, "You have been signed out safely.")
    return redirect("accounts:login")


def password_reset_request_view(request):
    if request.user.is_authenticated:
        return redirect("core:dashboard")

    form = ForgotPasswordForm(request.POST or None)
    submitted = False

    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"].strip()
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user:
            raw_token = create_password_reset_token(user)
            send_password_reset_email(request, user, raw_token)
            log_audit_event(
                action="auth.password_reset_requested",
                user=user,
                request=request,
                entity_type="User",
                entity_id=user.pk,
                description="Password reset link generated and dispatched.",
            )
        else:
            log_audit_event(
                action="auth.password_reset_unknown_email",
                user=None,
                request=request,
                description=f"Reset requested for unrecognized email '{email[:80]}'.",
            )
        # Always display a generic message to prevent email enumeration
        submitted = True
        messages.success(
            request,
            "If an active account matches that email address, password reset instructions have been sent.",
        )

    return render(
        request,
        "accounts/password_reset_request.html",
        {"form": form, "submitted": submitted, "page_title": "Reset Password"},
    )


def password_reset_confirm_view(request, token: str):
    token_obj = get_valid_reset_token(token)
    if not token_obj:
        messages.error(request, "This password reset link is invalid or has expired.")
        return redirect("accounts:password_reset_request")

    user = token_obj.user
    form = ResetPasswordConfirmForm(user, request.POST or None)

    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user.set_password(form.cleaned_data["new_password1"])
            user.must_change_password = False
            user.failed_login_attempts = 0
            user.locked_until = None
            user.save(
                update_fields=[
                    "password",
                    "must_change_password",
                    "failed_login_attempts",
                    "locked_until",
                    "updated_at",
                ]
            )
            token_obj.used_at = timezone.now()
            token_obj.save(update_fields=["used_at"])
            revoke_all_user_sessions(user)

        log_audit_event(
            action="auth.password_reset_completed",
            user=user,
            request=request,
            entity_type="User",
            entity_id=user.pk,
            description="Password reset completed; previous sessions revoked.",
        )
        messages.success(request, "Your password has been reset. You can now sign in.")
        return redirect("accounts:login")

    return render(
        request,
        "accounts/password_reset_confirm.html",
        {"form": form, "page_title": "Set New Password"},
    )


@login_required
def change_password_view(request):
    form = PasswordChangeSecureForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = request.user
        user.set_password(form.cleaned_data["new_password1"])
        user.must_change_password = False
        user.save(update_fields=["password", "must_change_password", "updated_at"])
        update_session_auth_hash(request, user)
        record_user_session(request, user)
        revoke_all_user_sessions(user, exclude_session_key=request.session.session_key)
        log_audit_event(
            action="auth.password_changed",
            user=user,
            request=request,
            entity_type="User",
            entity_id=user.pk,
            description="User changed password and revoked other sessions.",
        )
        messages.success(request, "Your password has been updated securely.")
        return redirect("accounts:profile")

    return render(
        request,
        "accounts/change_password.html",
        {
            "form": form,
            "page_title": "Change Password",
            "breadcrumb": "Account / Security",
        },
    )


@login_required
def profile_view(request):
    form = ProfileUpdateForm(request.POST or None, request.FILES or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        old_data = {
            "first_name": request.user.first_name,
            "middle_name": request.user.middle_name,
            "last_name": request.user.last_name,
            "phone": request.user.phone,
        }
        try:
            updated = form.save(commit=False)
            avatar_file = form.cleaned_data.get("avatar_upload")
            if form.cleaned_data.get("remove_avatar"):
                if updated.avatar:
                    updated.avatar.delete(save=False)
                updated.avatar = None
            elif avatar_file:
                from apps.students.services import validate_and_sanitize_photo

                clean_file = validate_and_sanitize_photo(avatar_file)
                if updated.avatar:
                    updated.avatar.delete(save=False)
                updated.avatar = clean_file
            updated.save()
        except ValidationError as exc:
            form.add_error("avatar_upload", exc)
        else:
            new_data = {
                "first_name": updated.first_name,
                "middle_name": updated.middle_name,
                "last_name": updated.last_name,
                "phone": updated.phone,
            }
            log_audit_event(
                action="users.profile_updated",
                user=request.user,
                request=request,
                entity_type="User",
                entity_id=request.user.pk,
                description="User updated own profile details.",
                old_values=old_data,
                new_values=new_data,
            )
            messages.success(request, "Profile updated successfully.")
            return redirect("accounts:profile")

    current_key_hash = (
        hash_token(request.session.session_key) if request.session.session_key else ""
    )
    sessions = UserSession.objects.filter(
        user=request.user, revoked_at__isnull=True, expires_at__gt=timezone.now()
    ).order_by("-last_active_at")
    role_assignments = request.user.user_roles.select_related("role")

    return render(
        request,
        "accounts/profile.html",
        {
            "form": form,
            "sessions": sessions,
            "current_key_hash": current_key_hash,
            "role_assignments": role_assignments,
            "page_title": "My Profile",
            "breadcrumb": "Account / Profile & Sessions",
        },
    )


@login_required
def user_avatar_view(request, user_id: int):
    """Serve private user avatar securely with object-level authorization."""
    target_user = get_object_or_404(User, pk=user_id)
    allowed = (
        request.user.pk == target_user.pk
        or request.user.has_perm_code("users.manage")
        or request.user.has_perm_code("students.view")
        or request.user.has_perm_code("instructors.view")
    )
    if not allowed:
        raise PermissionDenied("You are not authorized to view this profile picture.")

    image_field = target_user.avatar
    if not image_field:
        stu = getattr(target_user, "student_profile", None)
        if stu and stu.photo:
            image_field = stu.photo

    if not image_field:
        raise Http404("No profile picture uploaded.")

    response = FileResponse(image_field.open("rb"))
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, max-age=300"
    return response


@require_POST
@login_required
def revoke_session_view(request, session_id: int):
    session_obj = get_object_or_404(UserSession, pk=session_id)
    if session_obj.user_id != request.user.pk and not request.user.has_perm_code("users.manage"):
        messages.error(request, "You cannot revoke another user's session.")
        return redirect("accounts:profile")

    revoke_user_session(session_obj)
    log_audit_event(
        action="auth.session_revoked",
        user=request.user,
        request=request,
        entity_type="UserSession",
        entity_id=session_obj.pk,
        description=f"Revoked session for user '{session_obj.user.username}'.",
    )
    messages.success(request, "Selected session has been revoked.")
    next_target = request.POST.get("next")
    if next_target == "user_detail":
        return redirect("accounts:user_detail", user_id=session_obj.user_id)
    return redirect("accounts:profile")


@require_POST
@login_required
def revoke_other_sessions_view(request):
    count = revoke_all_user_sessions(
        request.user, exclude_session_key=request.session.session_key
    )
    log_audit_event(
        action="auth.other_sessions_revoked",
        user=request.user,
        request=request,
        entity_type="User",
        entity_id=request.user.pk,
        description=f"Revoked {count} other active session(s).",
    )
    messages.success(request, f"Signed out {count} other active session(s).")
    return redirect("accounts:profile")


# ---------------------------------------------------------------------------
# Super Administrator / RBAC Management Views
# ---------------------------------------------------------------------------


@permission_required("users.manage")
def user_list_view(request):
    query = request.GET.get("q", "").strip()
    role_code = request.GET.get("role", "").strip()
    status = request.GET.get("status", "").strip()

    users_qs = User.objects.prefetch_related("user_roles__role").order_by("username")
    if query:
        users_qs = users_qs.filter(
            Q(username__icontains=query)
            | Q(email__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
        )
    if role_code:
        users_qs = users_qs.filter(user_roles__role__code=role_code).distinct()
    if status == "active":
        users_qs = users_qs.filter(is_active=True)
    elif status == "inactive":
        users_qs = users_qs.filter(is_active=False)
    elif status == "locked":
        users_qs = users_qs.filter(locked_until__gt=timezone.now())

    paginator = Paginator(users_qs, 15)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "accounts/user_list.html",
        {
            "page_obj": page_obj,
            "roles": Role.objects.all(),
            "query": query,
            "selected_role": role_code,
            "selected_status": status,
            "page_title": "User Management",
            "breadcrumb": "Administration / Users",
        },
    )


@permission_required("users.manage")
def user_create_view(request):
    form = AdminUserCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save(commit=False)
            user.set_password(form.cleaned_data["password"])
            user.must_change_password = form.cleaned_data.get("must_change_password", True)
            user.save()
            for role in form.cleaned_data["roles"]:
                UserRole.objects.create(
                    user=user,
                    role=role,
                    scope_type=UserRole.ScopeType.GLOBAL,
                    assigned_by=request.user,
                )
        log_audit_event(
            action="users.created",
            user=request.user,
            request=request,
            entity_type="User",
            entity_id=user.pk,
            description=f"Created user '{user.username}'.",
            new_values={
                "username": user.username,
                "email": user.email,
                "roles": [r.code for r in form.cleaned_data["roles"]],
                "is_active": user.is_active,
            },
        )
        messages.success(request, f"User '{user.username}' created successfully.")
        return redirect("accounts:user_detail", user_id=user.pk)

    return render(
        request,
        "accounts/user_form.html",
        {
            "form": form,
            "mode": "create",
            "page_title": "Create User Account",
            "breadcrumb": "Administration / Users / Create",
        },
    )


@permission_required("users.manage")
def user_detail_view(request, user_id: int):
    target_user = get_object_or_404(
        User.objects.prefetch_related("user_roles__role"), pk=user_id
    )
    active_sessions = UserSession.objects.filter(
        user=target_user, revoked_at__isnull=True, expires_at__gt=timezone.now()
    ).order_by("-last_active_at")
    recent_logs = AuditLog.objects.filter(
        Q(user=target_user) | Q(entity_type="User", entity_id=str(target_user.pk))
    ).select_related("user")[:15]

    return render(
        request,
        "accounts/user_detail.html",
        {
            "target_user": target_user,
            "active_sessions": active_sessions,
            "recent_logs": recent_logs,
            "page_title": target_user.full_display_name,
            "breadcrumb": f"Administration / Users / {target_user.username}",
        },
    )


@permission_required("users.manage")
def user_edit_view(request, user_id: int):
    target_user = get_object_or_404(User, pk=user_id)
    form = AdminUserEditForm(request.POST or None, request.FILES or None, instance=target_user)

    if request.method == "POST" and form.is_valid():
        if target_user.pk == request.user.pk and not form.cleaned_data["is_active"]:
            form.add_error("is_active", "You cannot deactivate your own account.")
        else:
            old_roles = sorted(target_user.get_role_codes())
            old_active = target_user.is_active
            try:
                with transaction.atomic():
                    updated = form.save(commit=False)
                    if form.cleaned_data.get("reset_lockout"):
                        updated.failed_login_attempts = 0
                        updated.locked_until = None
                    avatar_file = form.cleaned_data.get("avatar_upload")
                    if form.cleaned_data.get("remove_avatar"):
                        if updated.avatar:
                            updated.avatar.delete(save=False)
                        updated.avatar = None
                    elif avatar_file:
                        from apps.students.services import validate_and_sanitize_photo

                        clean_file = validate_and_sanitize_photo(avatar_file)
                        if updated.avatar:
                            updated.avatar.delete(save=False)
                        updated.avatar = clean_file
                    updated.save()

                    selected_roles = form.cleaned_data["roles"]
                    UserRole.objects.filter(
                        user=updated, scope_type=UserRole.ScopeType.GLOBAL
                    ).exclude(role__in=selected_roles).delete()
                    for role in selected_roles:
                        UserRole.objects.get_or_create(
                            user=updated,
                            role=role,
                            scope_type=UserRole.ScopeType.GLOBAL,
                            scope_id=None,
                            defaults={"assigned_by": request.user},
                        )
                    if not updated.is_active:
                        revoke_all_user_sessions(updated)
            except ValidationError as exc:
                form.add_error("avatar_upload", exc)
            else:
                log_audit_event(
                    action="users.updated",
                    user=request.user,
                    request=request,
                    entity_type="User",
                    entity_id=updated.pk,
                    description=f"Updated user '{updated.username}'.",
                    old_values={"is_active": old_active, "roles": old_roles},
                    new_values={
                        "is_active": updated.is_active,
                        "roles": sorted(r.code for r in selected_roles),
                    },
                )
                messages.success(request, f"User '{updated.username}' updated.")
                return redirect("accounts:user_detail", user_id=updated.pk)

    return render(
        request,
        "accounts/user_form.html",
        {
            "form": form,
            "target_user": target_user,
            "mode": "edit",
            "page_title": f"Edit {target_user.username}",
            "breadcrumb": f"Administration / Users / {target_user.username} / Edit",
        },
    )


@require_POST
@permission_required("users.manage")
def user_toggle_active_view(request, user_id: int):
    target_user = get_object_or_404(User, pk=user_id)
    if target_user.pk == request.user.pk:
        messages.error(request, "You cannot deactivate your own account.")
        return redirect("accounts:user_detail", user_id=target_user.pk)

    previous = target_user.is_active
    target_user.is_active = not previous
    target_user.save(update_fields=["is_active", "updated_at"])
    if not target_user.is_active:
        revoke_all_user_sessions(target_user)

    log_audit_event(
        action="users.activated" if target_user.is_active else "users.deactivated",
        user=request.user,
        request=request,
        entity_type="User",
        entity_id=target_user.pk,
        description=f"Toggled active status for '{target_user.username}'.",
        old_values={"is_active": previous},
        new_values={"is_active": target_user.is_active},
    )
    state = "activated" if target_user.is_active else "deactivated"
    messages.success(request, f"Account '{target_user.username}' has been {state}.")
    return redirect("accounts:user_detail", user_id=target_user.pk)


@permission_required("roles.manage")
def role_list_view(request):
    roles = Role.objects.annotate(
        permission_count=Count("role_permissions", distinct=True),
        user_count=Count("user_assignments__user", distinct=True),
    ).order_by("name")
    return render(
        request,
        "accounts/role_list.html",
        {
            "roles": roles,
            "page_title": "Roles & Permissions",
            "breadcrumb": "Administration / RBAC",
        },
    )


@permission_required("roles.manage")
def role_permissions_view(request, role_id: int):
    role = get_object_or_404(Role, pk=role_id)
    current_perm_ids = set(
        RolePermission.objects.filter(role=role).values_list("permission_id", flat=True)
    )
    all_permissions = Permission.objects.all().order_by("module", "code")

    grouped: dict[str, list[Permission]] = {}
    for perm in all_permissions:
        grouped.setdefault(perm.module, []).append(perm)

    form = RolePermissionUpdateForm(
        request.POST or None,
        initial={"permissions": list(current_perm_ids)},
    )
    if request.method == "POST" and form.is_valid():
        selected = form.cleaned_data["permissions"]
        selected_ids = {p.pk for p in selected}
        with transaction.atomic():
            RolePermission.objects.filter(role=role).exclude(
                permission_id__in=selected_ids
            ).delete()
            for perm in selected:
                RolePermission.objects.get_or_create(role=role, permission=perm)

        log_audit_event(
            action="roles.permissions_updated",
            user=request.user,
            request=request,
            entity_type="Role",
            entity_id=role.pk,
            description=f"Updated permissions for role '{role.code}'.",
            new_values={"permission_codes": sorted(p.code for p in selected)},
        )
        messages.success(request, f"Permissions updated for {role.name}.")
        return redirect("accounts:role_list")

    return render(
        request,
        "accounts/role_permissions.html",
        {
            "role": role,
            "grouped_permissions": grouped,
            "current_perm_ids": current_perm_ids,
            "page_title": f"Permissions: {role.name}",
            "breadcrumb": f"Administration / RBAC / {role.name}",
        },
    )


@permission_required("audit.view")
def audit_log_list_view(request):
    query = request.GET.get("q", "").strip()
    action = request.GET.get("action", "").strip()

    logs_qs = AuditLog.objects.select_related("user").order_by("-created_at")
    if query:
        logs_qs = logs_qs.filter(
            Q(user__username__icontains=query)
            | Q(description__icontains=query)
            | Q(entity_type__icontains=query)
            | Q(entity_id__icontains=query)
        )
    if action:
        logs_qs = logs_qs.filter(action__icontains=action)

    actions = AuditLog.objects.values_list("action", flat=True).distinct().order_by("action")
    paginator = Paginator(logs_qs, 25)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "accounts/audit_logs.html",
        {
            "page_obj": page_obj,
            "actions": actions,
            "query": query,
            "selected_action": action,
            "page_title": "System Audit Logs",
            "breadcrumb": "Administration / Security Logs",
        },
    )
