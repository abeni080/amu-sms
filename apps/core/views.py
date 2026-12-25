"""Core shell views: role-aware dashboard, public health check, and error handlers."""
import django
from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone

from apps.academics.models import Semester
from apps.accounts.models import AuditLog, Role, User, UserSession
from apps.grading.models import Grade, StudentSemesterSummary
from apps.registration.models import CourseRegistration
from apps.registration.services import get_student_active_credits
from apps.students.models import Student

from .models import AcademicSetting


def _check_database() -> tuple[bool, str]:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return True, connection.vendor.capitalize()
    except Exception:
        return False, connection.vendor.capitalize()


@login_required
def dashboard(request):
    """Role-specific landing dashboard driven by RBAC permissions."""
    db_ok, db_vendor = _check_database()
    user = request.user
    role_codes = user.get_role_codes()
    if user.is_superuser:
        role_codes.add("super_admin")

    context = {
        "page_title": "Dashboard",
        "breadcrumb": "Overview",
        "db_ok": db_ok,
        "db_vendor": db_vendor,
        "django_version": django.get_version(),
        "role_codes": role_codes,
    }

    if "super_admin" in role_codes:
        context.update(
            {
                "dashboard_variant": "super_admin",
                "total_users": User.objects.count(),
                "active_users": User.objects.filter(is_active=True).count(),
                "locked_users": User.objects.filter(locked_until__gt=timezone.now()).count(),
                "total_roles": Role.objects.count(),
                "active_sessions_count": UserSession.objects.filter(
                    revoked_at__isnull=True, expires_at__gt=timezone.now()
                ).count(),
                "settings_count": AcademicSetting.objects.count(),
                "recent_audit_logs": AuditLog.objects.select_related("user")[:8],
            }
        )
    elif "registrar" in role_codes:
        context["dashboard_variant"] = "registrar"
    elif "department_head" in role_codes:
        context["dashboard_variant"] = "department_head"
    elif "instructor" in role_codes:
        context["dashboard_variant"] = "instructor"
    else:
        context["dashboard_variant"] = "student"
        student = (
            Student.objects.filter(user=user)
            .select_related("department", "department__college", "program")
            .first()
        )
        active_semester = (
            Semester.objects.filter(status=Semester.Status.ACTIVE)
            .select_related("academic_year")
            .first()
        )
        context["student_profile"] = student
        context["active_semester"] = active_semester
        if student:
            current_regs = []
            current_credits = 0
            if active_semester:
                current_regs = list(
                    CourseRegistration.objects.filter(student=student, semester=active_semester)
                    .exclude(status=CourseRegistration.Status.DROPPED)
                    .select_related("course_offering__course")
                    .order_by("course_offering__course__course_code")
                )
                current_credits = get_student_active_credits(student, active_semester)

            summaries = list(
                StudentSemesterSummary.objects.filter(student=student)
                .select_related("semester")
                .order_by("semester__start_date", "semester__term_number")
            )
            latest_summary = summaries[-1] if summaries else None
            recent_grades = list(
                Grade.objects.filter(
                    registration__student=student,
                    status__in=[Grade.Status.PUBLISHED, Grade.Status.LOCKED],
                )
                .select_related("registration__course_offering__course", "registration__semester")
                .order_by("-published_at")[:6]
            )
            chart_payload = {
                "labels": [s.semester.name for s in summaries],
                "gpa": [float(s.semester_gpa) for s in summaries],
                "cgpa": [float(s.cgpa) for s in summaries],
                "max_gpa": float(latest_summary.grading_scale.max_gpa_point)
                if latest_summary and latest_summary.grading_scale
                else 4.0,
            }
            from apps.announcements.services import get_visible_announcements_for_user
            from apps.attendance.services import summarize_registration_attendance

            att_rates = [
                summarize_registration_attendance(r)
                for r in current_regs
                if r.status in (CourseRegistration.Status.APPROVED, CourseRegistration.Status.COMPLETED)
            ]
            att_with_data = [a["percentage"] for a in att_rates if a["total"] > 0]
            avg_attendance = round(sum(att_with_data) / len(att_with_data), 1) if att_with_data else None

            context.update(
                {
                    "current_regs": current_regs,
                    "current_credits": current_credits,
                    "latest_summary": latest_summary,
                    "recent_grades": recent_grades,
                    "gpa_chart_data": chart_payload,
                    "avg_attendance": avg_attendance,
                    "recent_announcements": get_visible_announcements_for_user(user)[:4],
                }
            )

    return render(request, "core/dashboard.html", context)


def health_check(request):
    """Public JSON health check endpoint for monitoring/Docker."""
    db_ok, db_vendor = _check_database()
    status_code = 200 if db_ok else 503
    return JsonResponse(
        {
            "status": "ok" if db_ok else "degraded",
            "database": {"connected": db_ok, "vendor": db_vendor},
            "django_version": django.get_version(),
        },
        status=status_code,
    )


def error_403(request, exception=None):
    return render(request, "errors/403.html", {"page_title": "Access Denied"}, status=403)


def error_404(request, exception=None):
    return render(request, "errors/404.html", {"page_title": "Page Not Found"}, status=404)


def error_500(request):
    return render(request, "errors/500.html", {"page_title": "Server Error"}, status=500)
