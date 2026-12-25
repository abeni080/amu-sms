"""Attendance percentage calculation and low-attendance flagging services."""
from decimal import Decimal, ROUND_HALF_UP

from apps.academics.models import CourseOffering
from apps.core.services import get_setting
from apps.registration.models import CourseRegistration

from .models import AttendanceRecord, AttendanceSession

COUNTED_PRESENT_STATUSES = {
    AttendanceRecord.Status.PRESENT,
    AttendanceRecord.Status.LATE,
    AttendanceRecord.Status.EXCUSED,
}


def get_min_attendance_percent() -> Decimal:
    return Decimal(str(get_setting("attendance_min_percent", "75")))


def summarize_registration_attendance(registration: CourseRegistration) -> dict:
    """Compute counts, percentage, and low-attendance warning for one registration."""
    records = list(
        AttendanceRecord.objects.filter(registration=registration)
        .select_related("attendance_session")
    )
    total = len(records)
    present = sum(1 for r in records if r.status == AttendanceRecord.Status.PRESENT)
    late = sum(1 for r in records if r.status == AttendanceRecord.Status.LATE)
    excused = sum(1 for r in records if r.status == AttendanceRecord.Status.EXCUSED)
    absent = sum(1 for r in records if r.status == AttendanceRecord.Status.ABSENT)
    attended = present + late + excused

    if total > 0:
        pct = (Decimal(attended) * Decimal("100") / Decimal(total)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    else:
        pct = Decimal("0.00")

    threshold = get_min_attendance_percent()
    return {
        "registration": registration,
        "total": total,
        "present": present,
        "late": late,
        "excused": excused,
        "absent": absent,
        "attended": attended,
        "percentage": pct,
        "is_low": total > 0 and pct < threshold,
        "threshold": threshold,
    }


def get_offering_attendance_report(offering: CourseOffering) -> dict:
    sessions = list(offering.attendance_sessions.order_by("session_date", "created_at"))
    regs = list(
        CourseRegistration.objects.filter(
            course_offering=offering,
            status__in=[CourseRegistration.Status.APPROVED, CourseRegistration.Status.COMPLETED],
        )
        .select_related("student__user")
        .order_by("student__student_id_number")
    )

    records_map = {
        (r.registration_id, r.attendance_session_id): r.status
        for r in AttendanceRecord.objects.filter(attendance_session__course_offering=offering)
    }

    threshold = get_min_attendance_percent()
    rows = []
    for reg in regs:
        total = 0
        attended = 0
        absent = 0
        for s in sessions:
            st = records_map.get((reg.pk, s.pk))
            if st is None:
                continue
            total += 1
            if st in COUNTED_PRESENT_STATUSES:
                attended += 1
            elif st == AttendanceRecord.Status.ABSENT:
                absent += 1
        pct = (
            (Decimal(attended) * Decimal("100") / Decimal(total)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if total > 0
            else Decimal("0.00")
        )
        rows.append(
            {
                "registration": reg,
                "total": total,
                "attended": attended,
                "absent": absent,
                "percentage": pct,
                "is_low": total > 0 and pct < threshold,
            }
        )

    return {
        "offering": offering,
        "sessions": sessions,
        "rows": rows,
        "threshold": threshold,
    }
