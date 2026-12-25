"""Module 11: Configurable system settings and database backup utility."""
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.core.management import call_command
from django.db import connection
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.decorators import permission_required
from apps.accounts.services import log_audit_event
from apps.core.models import AcademicSetting


@permission_required("settings.manage")
def settings_list_view(request):
    items = AcademicSetting.objects.all().order_by("category", "setting_key")
    return render(
        request,
        "administration/settings.html",
        {
            "settings_list": items,
            "page_title": "System Settings",
            "breadcrumb": "Administration / Configurable Rules",
        },
    )


@require_POST
@permission_required("settings.manage")
def setting_update_view(request, pk: int):
    obj = get_object_or_404(AcademicSetting, pk=pk)
    new_val = request.POST.get("setting_value", "").strip()
    old_val = obj.setting_value
    obj.setting_value = new_val
    obj.is_demo_default = False
    obj.updated_by = request.user
    obj.save(update_fields=["setting_value", "is_demo_default", "updated_by", "updated_at"])
    log_audit_event(
        action="settings.updated",
        request=request,
        entity_type="AcademicSetting",
        entity_id=obj.pk,
        description=f"Updated setting '{obj.setting_key}'.",
        old_values={"value": old_val},
        new_values={"value": new_val},
    )
    messages.success(request, f"Updated '{obj.setting_key}'.")
    return redirect("administration:settings")


@permission_required("backups.manage")
def backups_view(request):
    backup_dir = Path(settings.BASE_DIR) / "database" / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    files = sorted(
        [
            {"name": p.name, "size_kb": round(p.stat().st_size / 1024, 1), "mtime": datetime.fromtimestamp(p.stat().st_mtime)}
            for p in backup_dir.iterdir()
            if p.is_file() and p.name != ".gitkeep"
        ],
        key=lambda x: x["mtime"],
        reverse=True,
    )
    return render(
        request,
        "administration/backups.html",
        {
            "db_vendor": connection.vendor.capitalize(),
            "db_name": settings.DATABASES["default"]["NAME"],
            "backups": files,
            "page_title": "Database Backups & Recovery",
            "breadcrumb": "Administration / Backups",
        },
    )


@require_POST
@permission_required("backups.manage")
def backup_create_view(request):
    backup_dir = Path(settings.BASE_DIR) / "database" / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    filename = f"amu_sms_backup_{datetime.now():%Y%m%d_%H%M%S}.json"
    target = backup_dir / filename
    with open(target, "w", encoding="utf-8") as fh:
        call_command(
            "dumpdata",
            "--natural-foreign",
            "--natural-primary",
            exclude=["contenttypes", "auth.permission", "sessions.session"],
            indent=2,
            stdout=fh,
        )
    log_audit_event(
        action="backups.created",
        request=request,
        entity_type="Backup",
        entity_id=filename,
        description=f"Created logical JSON backup '{filename}'.",
    )
    messages.success(request, f"Backup '{filename}' created safely in database/backups/.")
    return redirect("administration:backups")
