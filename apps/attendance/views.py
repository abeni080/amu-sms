"""Attendance hub, course matrix, session creation/marking, and student view."""
from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.academics.models import CourseOffering
from apps.accounts.decorators import permission_required
from apps.accounts.services import log_audit_event
from apps.instructors.services import is_user_assigned_to_offering
from apps.registration.models import CourseRegistration
from apps.students.models import Student

from .models import AttendanceRecord, AttendanceSession
from .services import (
    get_min_attendance_percent,
    get_offering_attendance_report,
    summarize_registration_attendance,
)


def _can_record_offering(user, offering_id: int) -> bool:
    if user.has_perm_code("grading.publish") or user.has_perm_code("grading.approve"):
        return True
    return user.has_perm_code("attendance.record") and is_user_assigned_to_offering(user, offering_id)


@login_required
def attendance_home_view(request):
    user = request.user
    if user.has_perm_code("attendance.record") or user.has_perm_code("attendance.view"):
        if user.has_perm_code("grading.approve") or user.has_perm_code("grading.publish"):
            offerings = CourseOffering.objects.select_related("course", "semester").annotate(
                session_count=Count("attendance_sessions")
            ).order_by("-semester__start_date", "course__course_code")
        else:
            offerings = CourseOffering.objects.filter(
                instructor_assignments__instructor__user=user
            ).select_related("course", "semester").annotate(
                session_count=Count("attendance_sessions")
            ).distinct()
        return render(
            request,
            "attendance/index.html",
            {
                "offerings": offerings,
                "threshold": get_min_attendance_percent(),
                "page_title": "Attendance Management",
                "breadcrumb": "Attendance / Course Offerings",
            },
        )
    if user.has_perm_code("attendance.view_own"):
        return redirect("attendance:my_attendance")
    raise PermissionDenied("You do not have access to attendance.")


@login_required
def offering_attendance_view(request, offering_id: int):
    offering = get_object_or_404(
        CourseOffering.objects.select_related("course", "semester"), pk=offering_id
    )
    can_view_all = request.user.has_perm_code("grading.approve") or request.user.has_perm_code("grading.publish")
    can_record = _can_record_offering(request.user, offering.pk)
    if not (can_view_all or can_record):
        raise PermissionDenied("You are not authorized to view attendance for this offering.")

    report = get_offering_attendance_report(offering)
    return render(
        request,
        "attendance/offering_attendance.html",
        {
            **report,
            "session_types": AttendanceSession.SessionType.choices,
            "today_iso": date.today().isoformat(),
            "can_record": can_record,
            "page_title": f"Attendance: {offering.course.course_code} [Sec {offering.section_code}]",
            "breadcrumb": f"Attendance / {offering.course.course_code}",
        },
    )


@require_POST
@login_required
def create_session_view(request, offering_id: int):
    offering = get_object_or_404(CourseOffering, pk=offering_id)
    if not _can_record_offering(request.user, offering.pk):
        raise PermissionDenied("You are not authorized to record attendance for this offering.")

    raw_date = request.POST.get("session_date", "").strip() or date.today().isoformat()
    topic = request.POST.get("topic", "").strip()
    session_type = request.POST.get("session_type", AttendanceSession.SessionType.LECTURE)
    if session_type not in dict(AttendanceSession.SessionType.choices):
        session_type = AttendanceSession.SessionType.LECTURE

    try:
        sess_date = date.fromisoformat(raw_date)
    except ValueError:
        messages.error(request, "Invalid session date.")
        return redirect("attendance:offering", offering_id=offering.pk)

    session_obj = AttendanceSession.objects.create(
        course_offering=offering,
        session_date=sess_date,
        topic=topic,
        session_type=session_type,
        recorded_by=request.user,
    )
    log_audit_event(
        action="attendance.session_created",
        request=request,
        entity_type="AttendanceSession",
        entity_id=session_obj.pk,
        description=f"Created attendance session for {offering} on {sess_date}.",
    )
    return redirect("attendance:mark_session", session_id=session_obj.pk)


@login_required
def mark_session_view(request, session_id: int):
    session_obj = get_object_or_404(
        AttendanceSession.objects.select_related("course_offering__course", "course_offering__semester"),
        pk=session_id,
    )
    offering = session_obj.course_offering
    if not _can_record_offering(request.user, offering.pk):
        raise PermissionDenied("You are not authorized to mark attendance for this session.")

    regs = list(
        CourseRegistration.objects.filter(
            course_offering=offering,
            status__in=[CourseRegistration.Status.APPROVED, CourseRegistration.Status.COMPLETED],
        )
        .select_related("student__user")
        .order_by("student__student_id_number")
    )

    if request.method == "POST":
        valid_statuses = set(dict(AttendanceRecord.Status.choices).keys())
        saved = 0
        with transaction.atomic():
            for reg in regs:
                status_val = request.POST.get(f"status_{reg.pk}", "").strip()
                remarks_val = request.POST.get(f"remarks_{reg.pk}", "").strip()
                if status_val not in valid_statuses:
                    continue
                AttendanceRecord.objects.update_or_create(
                    attendance_session=session_obj,
                    registration=reg,
                    defaults={"status": status_val, "remarks": remarks_val},
                )
                saved += 1
        log_audit_event(
            action="attendance.marked",
            request=request,
            entity_type="AttendanceSession",
            entity_id=session_obj.pk,
            description=f"Recorded attendance for {saved} student(s) in {offering}.",
        )
        messages.success(request, f"Saved attendance for {saved} student(s).")
        return redirect("attendance:offering", offering_id=offering.pk)

    existing = {
        r.registration_id: r for r in AttendanceRecord.objects.filter(attendance_session=session_obj)
    }
    rows = [
        {"registration": reg, "record": existing.get(reg.pk)}
        for reg in regs
    ]

    return render(
        request,
        "attendance/mark_session.html",
        {
            "session": session_obj,
            "offering": offering,
            "rows": rows,
            "statuses": AttendanceRecord.Status.choices,
            "page_title": f"Mark Attendance: {offering.course.course_code}",
            "breadcrumb": f"Attendance / {offering.course.course_code} / {session_obj.session_date}",
        },
    )


@permission_required("attendance.view_own")
def my_attendance_view(request):
    student = Student.objects.filter(user=request.user).first()
    summaries = []
    if student:
        regs = (
            CourseRegistration.objects.filter(
                student=student,
                status__in=[CourseRegistration.Status.APPROVED, CourseRegistration.Status.COMPLETED],
            )
            .select_related("course_offering__course", "semester")
            .order_by("-semester__start_date", "course_offering__course__course_code")
        )
        for reg in regs:
            summaries.append(summarize_registration_attendance(reg))

    return render(
        request,
        "attendance/my_attendance.html",
        {
            "student": student,
            "summaries": summaries,
            "threshold": get_min_attendance_percent(),
            "page_title": "My Attendance",
            "breadcrumb": "Attendance / My Summary",
        },
    )
