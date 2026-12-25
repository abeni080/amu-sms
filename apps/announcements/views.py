"""Announcements feed, publisher, and personal notification inbox views."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.accounts.decorators import permission_required
from apps.accounts.services import log_audit_event

from .models import Announcement, Notification
from .services import dispatch_announcement_notifications, get_visible_announcements_for_user


@login_required
def announcement_list_view(request):
    announcements = get_visible_announcements_for_user(request.user)
    return render(
        request,
        "announcements/list.html",
        {
            "announcements": announcements,
            "scopes": Announcement.TargetScope.choices,
            "priorities": Announcement.Priority.choices,
            "can_publish": request.user.has_perm_code("announcements.publish"),
            "page_title": "Announcements",
            "breadcrumb": "Communications / Announcements",
        },
    )


@require_POST
@permission_required("announcements.publish")
def announcement_create_view(request):
    title = request.POST.get("title", "").strip()
    content = request.POST.get("content", "").strip()
    target_scope = request.POST.get("target_scope", Announcement.TargetScope.ALL)
    target_value = request.POST.get("target_value", "").strip()
    priority = request.POST.get("priority", Announcement.Priority.NORMAL)
    is_pinned = request.POST.get("is_pinned") == "on"

    if not (title and content):
        messages.error(request, "Announcement title and content are required.")
        return redirect("announcements:list")

    if target_scope not in dict(Announcement.TargetScope.choices):
        target_scope = Announcement.TargetScope.ALL
    if priority not in dict(Announcement.Priority.choices):
        priority = Announcement.Priority.NORMAL

    ann = Announcement.objects.create(
        title=title,
        content=content,
        author=request.user,
        target_scope=target_scope,
        target_value=target_value,
        priority=priority,
        is_pinned=is_pinned,
        published_at=timezone.now(),
        status=Announcement.Status.PUBLISHED,
    )
    notified = dispatch_announcement_notifications(ann)
    log_audit_event(
        action="announcements.published",
        request=request,
        entity_type="Announcement",
        entity_id=ann.pk,
        description=f"Published '{ann.title}' ({notified} notifications sent).",
    )
    messages.success(request, f"Announcement published and sent to {notified} user(s).")
    return redirect("announcements:list")


@require_POST
@permission_required("announcements.publish")
def announcement_archive_view(request, pk: int):
    ann = get_object_or_404(Announcement, pk=pk)
    ann.status = Announcement.Status.ARCHIVED
    ann.save(update_fields=["status", "updated_at"])
    messages.info(request, "Announcement archived.")
    return redirect("announcements:list")


@login_required
def notification_list_view(request):
    notifications = Notification.objects.filter(user=request.user).order_by("-created_at")[:100]
    return render(
        request,
        "announcements/notifications.html",
        {
            "notifications": notifications,
            "page_title": "Notifications",
            "breadcrumb": "Communications / Inbox",
        },
    )


@require_POST
@login_required
def notification_mark_read_view(request, pk: int):
    notif = get_object_or_404(Notification, pk=pk, user=request.user)
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = timezone.now()
        notif.save(update_fields=["is_read", "read_at"])
    if notif.link_url and url_has_allowed_host_and_scheme(
        notif.link_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(notif.link_url)
    return redirect("announcements:notifications")


@require_POST
@login_required
def notification_mark_all_read_view(request):
    Notification.objects.filter(user=request.user, is_read=False).update(
        is_read=True, read_at=timezone.now()
    )
    messages.success(request, "All notifications marked as read.")
    return redirect("announcements:notifications")
