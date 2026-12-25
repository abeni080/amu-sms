"""Authentication, lockout, session tracking, reset token, and audit services."""
from datetime import timedelta
import hashlib
import secrets
from typing import Optional

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.sessions.models import Session
from django.core.mail import send_mail
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from apps.core.services import get_setting

from .models import AuditLog, PasswordResetToken, User, UserSession


def hash_token(raw_token: str) -> str:
    """Return SHA-256 hex digest of a raw secret token or session key."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def get_client_ip(request) -> Optional[str]:
    if not request:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR") or None


def get_user_agent(request) -> str:
    if not request:
        return ""
    return (request.META.get("HTTP_USER_AGENT") or "")[:512]


def log_audit_event(
    *,
    action: str,
    user: Optional[User] = None,
    request=None,
    entity_type: str = "",
    entity_id: object = "",
    description: str = "",
    old_values: Optional[dict] = None,
    new_values: Optional[dict] = None,
) -> AuditLog:
    """Write an immutable entry to the audit_logs table."""
    actor = user
    if actor is None and request is not None and getattr(request, "user", None):
        if request.user.is_authenticated:
            actor = request.user

    return AuditLog.objects.create(
        user=actor,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id not in (None, "") else "",
        description=description,
        old_values=old_values,
        new_values=new_values,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


def authenticate_with_lockout(
    request, identifier: str, password: str
) -> tuple[Optional[User], Optional[str]]:
    """Authenticate by username or email with configurable brute-force lockout."""
    max_attempts = get_setting("max_failed_login_attempts", 5)
    lockout_minutes = get_setting("lockout_minutes", 15)

    identifier = (identifier or "").strip()
    if not identifier or not password:
        return None, "Please enter your username/email and password."

    candidate = User.objects.filter(
        Q(username__iexact=identifier) | Q(email__iexact=identifier)
    ).first()

    if candidate and candidate.is_locked:
        remaining = max(
            1, int((candidate.locked_until - timezone.now()).total_seconds() // 60) + 1
        )
        log_audit_event(
            action="auth.login_blocked_locked",
            user=candidate,
            request=request,
            entity_type="User",
            entity_id=candidate.pk,
            description=f"Login blocked while account locked ({remaining} min left).",
        )
        return (
            None,
            f"Account is temporarily locked due to repeated failed attempts. Try again in {remaining} minute(s).",
        )

    username_for_auth = candidate.username if candidate else identifier
    user = authenticate(request, username=username_for_auth, password=password)

    if user is None:
        if candidate:
            candidate.failed_login_attempts += 1
            updates = ["failed_login_attempts", "updated_at"]
            if candidate.failed_login_attempts >= max_attempts:
                candidate.locked_until = timezone.now() + timedelta(minutes=lockout_minutes)
                updates.append("locked_until")
                log_audit_event(
                    action="auth.account_locked",
                    user=candidate,
                    request=request,
                    entity_type="User",
                    entity_id=candidate.pk,
                    description=f"Account locked after {candidate.failed_login_attempts} failed attempts.",
                )
            else:
                log_audit_event(
                    action="auth.login_failed",
                    user=candidate,
                    request=request,
                    entity_type="User",
                    entity_id=candidate.pk,
                    description=f"Failed login attempt #{candidate.failed_login_attempts}.",
                )
            candidate.save(update_fields=updates)
        else:
            log_audit_event(
                action="auth.login_failed_unknown",
                user=None,
                request=request,
                description=f"Failed login for unknown identifier '{identifier[:64]}'.",
            )
        return None, "Invalid credentials. Please check your username/email and password."

    if not user.is_active:
        log_audit_event(
            action="auth.login_blocked_inactive",
            user=user,
            request=request,
            entity_type="User",
            entity_id=user.pk,
            description="Inactive account attempted login.",
        )
        return None, "Your account is deactivated. Please contact the administrator."

    # Clear failure counter & lockout on successful login
    if user.failed_login_attempts or user.locked_until:
        user.failed_login_attempts = 0
        user.locked_until = None
        user.save(update_fields=["failed_login_attempts", "locked_until", "updated_at"])

    return user, None


def record_user_session(request, user: User) -> UserSession:
    """Create a tracked UserSession row for the current Django session key."""
    if not request.session.session_key:
        request.session.save()

    key_hash = hash_token(request.session.session_key)
    expiry = request.session.get_expiry_date()
    session_obj, _ = UserSession.objects.update_or_create(
        session_key_hash=key_hash,
        defaults={
            "user": user,
            "ip_address": get_client_ip(request),
            "user_agent": get_user_agent(request),
            "last_active_at": timezone.now(),
            "expires_at": expiry,
            "revoked_at": None,
        },
    )
    return session_obj


def revoke_user_session(session_obj: UserSession) -> None:
    """Revoke a tracked session record and purge its backing Django session."""
    now = timezone.now()
    if not session_obj.revoked_at:
        session_obj.revoked_at = now
        session_obj.save(update_fields=["revoked_at"])

    # Remove matching Django DB session so the cookie immediately stops working.
    for dj_session in Session.objects.filter(expire_date__gte=now):
        if hash_token(dj_session.session_key) == session_obj.session_key_hash:
            dj_session.delete()
            break


def revoke_all_user_sessions(user: User, exclude_session_key: Optional[str] = None) -> int:
    """Revoke all active tracked sessions for a user (optionally keeping current)."""
    excluded_hash = hash_token(exclude_session_key) if exclude_session_key else None
    qs = UserSession.objects.filter(user=user, revoked_at__isnull=True)
    if excluded_hash:
        qs = qs.exclude(session_key_hash=excluded_hash)
    count = 0
    for session_obj in qs:
        revoke_user_session(session_obj)
        count += 1
    return count


def create_password_reset_token(user: User) -> str:
    """Invalidate old unused tokens, create a new hashed token, and return raw value."""
    PasswordResetToken.objects.filter(user=user, used_at__isnull=True).update(
        used_at=timezone.now()
    )
    expiry_hours = get_setting("password_reset_expiry_hours", 1)
    raw_token = secrets.token_urlsafe(32)
    PasswordResetToken.objects.create(
        user=user,
        token_hash=hash_token(raw_token),
        expires_at=timezone.now() + timedelta(hours=expiry_hours),
    )
    return raw_token


def get_valid_reset_token(raw_token: str) -> Optional[PasswordResetToken]:
    token_obj = (
        PasswordResetToken.objects.select_related("user")
        .filter(token_hash=hash_token(raw_token), used_at__isnull=True)
        .first()
    )
    if token_obj and token_obj.expires_at > timezone.now():
        return token_obj
    return None


def send_password_reset_email(request, user: User, raw_token: str) -> None:
    """Dispatch password reset instructions via configured EMAIL_BACKEND."""
    reset_path = reverse("accounts:password_reset_confirm", kwargs={"token": raw_token})
    reset_url = request.build_absolute_uri(reset_path)
    system_title = get_setting("system_title", settings.SYSTEM_TITLE)
    expiry_hours = get_setting("password_reset_expiry_hours", 1)

    subject = f"[{system_title}] Password Reset Request"
    body = (
        f"Hello {user.full_display_name},\n\n"
        f"A password reset was requested for your {system_title} account ({user.username}).\n"
        f"Click the link below within {expiry_hours} hour(s) to set a new password:\n\n"
        f"{reset_url}\n\n"
        f"If you did not request this reset, please ignore this email.\n"
    )
    send_mail(
        subject=subject,
        message=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )
