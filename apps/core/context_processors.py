"""Global template context processors for layout chrome and RBAC navigation."""
from django.conf import settings

from .services import get_setting


def site_context(request) -> dict:
    """Expose institution metadata, role badge, and RBAC permission codes to templates."""
    try:
        institution_name = get_setting("institution_name", settings.INSTITUTION_NAME)
        system_title = get_setting("system_title", settings.SYSTEM_TITLE)
        active_period = get_setting("active_academic_period_label", "Not Configured")
    except Exception:
        institution_name = settings.INSTITUTION_NAME
        system_title = settings.SYSTEM_TITLE
        active_period = "Not Configured"

    user_perms = set()
    user_roles = set()
    primary_role_name = ""
    unread_count = 0
    if getattr(request, "user", None) and request.user.is_authenticated:
        try:
            user_perms = request.user.get_permission_codes()
            user_roles = request.user.get_role_codes()
            pr = request.user.primary_role
            primary_role_name = pr.name if pr else ("Superuser" if request.user.is_superuser else "User")
            from apps.announcements.models import Notification

            unread_count = Notification.objects.filter(user=request.user, is_read=False).count()
        except Exception:
            pass

    return {
        "INSTITUTION_NAME": institution_name,
        "SYSTEM_TITLE": system_title,
        "ACTIVE_PERIOD_LABEL": active_period,
        "CURRENT_YEAR": 2026,
        "USER_PERMS": user_perms,
        "USER_ROLES": user_roles,
        "PRIMARY_ROLE_NAME": primary_role_name,
        "UNREAD_NOTIFICATIONS_COUNT": unread_count,
    }
