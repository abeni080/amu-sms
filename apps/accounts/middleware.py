"""Session revocation & forced password-change enforcement middleware."""
from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone

from .models import UserSession
from .services import hash_token


class SessionSecurityMiddleware:
    """Enforce server-side session revocation and must_change_password flag."""

    EXEMPT_PREFIXES = ("/static/", "/media/", "/health/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        if any(path.startswith(prefix) for prefix in self.EXEMPT_PREFIXES):
            return self.get_response(request)

        user = getattr(request, "user", None)
        if user and user.is_authenticated:
            # 1. Verify active account & non-revoked tracked session
            if not user.is_active:
                logout(request)
                messages.error(request, "Your account has been deactivated.")
                return redirect("accounts:login")

            session_key = request.session.session_key
            if session_key:
                key_hash = hash_token(session_key)
                tracked = UserSession.objects.filter(
                    user=user, session_key_hash=key_hash
                ).first()
                if tracked and tracked.revoked_at is not None:
                    logout(request)
                    messages.warning(
                        request, "Your session was ended. Please sign in again."
                    )
                    return redirect("accounts:login")
                if tracked:
                    now = timezone.now()
                    if (now - tracked.last_active_at).total_seconds() >= 60:
                        tracked.last_active_at = now
                        tracked.save(update_fields=["last_active_at"])

            # 2. Enforce forced password change (allow change-password and logout routes)
            if user.must_change_password:
                allowed = {
                    reverse("accounts:change_password"),
                    reverse("accounts:logout"),
                }
                if path not in allowed:
                    messages.info(
                        request, "For security, please change your temporary password."
                    )
                    return redirect("accounts:change_password")

        return self.get_response(request)
