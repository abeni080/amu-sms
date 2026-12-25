"""Transactional course registration validation & approval engine."""
from decimal import Decimal

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.academics.models import CourseOffering, CoursePrerequisite, Semester
from apps.accounts.services import log_audit_event
from apps.core.services import get_setting
from apps.students.models import Student

from .models import CourseRegistration

ACTIVE_REG_STATUSES = [
    CourseRegistration.Status.PENDING,
    CourseRegistration.Status.APPROVED,
    CourseRegistration.Status.COMPLETED,
]


def get_credit_limits() -> tuple[Decimal, Decimal]:
    """Return configurable (min_credits, max_credits) per semester (demo defaults)."""
    min_cr = Decimal(str(get_setting("reg_min_credits", "12")))
    max_cr = Decimal(str(get_setting("reg_max_credits", "21")))
    return min_cr, max_cr


def get_student_passed_courses(student: Student) -> dict[int, Decimal]:
    """Map course_id -> best grade_point for courses the student has passed/completed.

    Integrates seamlessly with grading.Grade once Phase 8 is installed.
    """
    passed: dict[int, Decimal] = {}

    # Check Grade table if grading app already defines Grade model (Phase 8+)
    try:
        Grade = apps.get_model("grading", "Grade")
    except LookupError:
        Grade = None

    if Grade is not None:
        qs = Grade.objects.filter(
            registration__student=student,
            status__in=["published", "locked"],
            grade_point__isnull=False,
        ).select_related("registration__course_offering", "grading_scale")
        for g in qs:
            course_id = g.registration.course_offering.course_id
            gp = g.grade_point or Decimal("0.00")
            # Consider passing if grade > 0 (or scale entry says is_passing)
            if gp > Decimal("0.00"):
                if course_id not in passed or gp > passed[course_id]:
                    passed[course_id] = gp

    # Also treat registrations explicitly marked COMPLETED as passed (baseline for Phase 7)
    for course_id in CourseRegistration.objects.filter(
        student=student, status=CourseRegistration.Status.COMPLETED
    ).values_list("course_offering__course_id", flat=True):
        passed.setdefault(course_id, Decimal("2.00"))

    return passed


def get_student_active_credits(student: Student, semester: Semester) -> Decimal:
    total = (
        CourseRegistration.objects.filter(
            student=student,
            semester=semester,
            status__in=ACTIVE_REG_STATUSES,
        ).aggregate(total=Sum("course_offering__course__credit_hours"))["total"]
    )
    return total if total is not None else Decimal("0.0")


def get_offering_enrolled_count(offering: CourseOffering) -> int:
    return CourseRegistration.objects.filter(
        course_offering=offering, status__in=ACTIVE_REG_STATUSES
    ).count()


def validate_registration_eligibility(
    student: Student, offering: CourseOffering, *, allow_override: bool = False
) -> tuple[list[str], list[str]]:
    """Validate all registration rules; return (blocking_errors, soft_warnings)."""
    errors: list[str] = []
    warnings: list[str] = []
    enforce_windows = bool(get_setting("reg_enforce_windows", False))
    _, max_credits = get_credit_limits()

    # 1. Student status & archived check
    if student.deleted_at is not None:
        errors.append("Archived students cannot register for courses.")
    elif student.academic_status not in (
        Student.AcademicStatus.ACTIVE,
        Student.AcademicStatus.PROBATION,
    ):
        msg = f"Students with status '{student.get_academic_status_display()}' cannot register."
        if allow_override:
            warnings.append(msg)
        else:
            errors.append(msg)

    # 2. Offering & semester state
    if offering.status != CourseOffering.Status.OPEN:
        msg = f"Offering {offering.course.course_code} [Sec {offering.section_code}] is not open."
        if allow_override:
            warnings.append(msg)
        else:
            errors.append(msg)

    if offering.semester.status != Semester.Status.ACTIVE:
        msg = f"Semester '{offering.semester.name}' is not active for registration."
        if allow_override:
            warnings.append(msg)
        else:
            errors.append(msg)

    # 3. Optional registration time window
    if enforce_windows and offering.semester.reg_open_at and offering.semester.reg_close_at:
        now = timezone.now()
        if not (offering.semester.reg_open_at <= now <= offering.semester.reg_close_at):
            msg = "The registration window for this semester is currently closed."
            if allow_override:
                warnings.append(msg)
            else:
                errors.append(msg)

    # 4. Duplicate registration check (exact offering OR same course in same semester)
    existing_same_offering = CourseRegistration.objects.filter(
        student=student, course_offering=offering, status__in=ACTIVE_REG_STATUSES
    ).exists()
    if existing_same_offering:
        errors.append("Already registered for this course section.")
        return errors, warnings

    existing_same_course = CourseRegistration.objects.filter(
        student=student,
        semester=offering.semester,
        course_offering__course=offering.course,
        status__in=ACTIVE_REG_STATUSES,
    ).exists()
    if existing_same_course:
        errors.append(f"Already registered for {offering.course.course_code} in another section this semester.")
        return errors, warnings

    # 5. Capacity check
    enrolled = get_offering_enrolled_count(offering)
    if enrolled >= offering.capacity:
        msg = f"Section is full ({enrolled}/{offering.capacity})."
        if allow_override:
            warnings.append(msg)
        else:
            errors.append(msg)

    # 6. Prerequisite & corequisite validation
    prereqs = CoursePrerequisite.objects.filter(course=offering.course).select_related(
        "prerequisite_course"
    )
    if prereqs.exists():
        passed = get_student_passed_courses(student)
        current_course_ids = set(
            CourseRegistration.objects.filter(
                student=student,
                semester=offering.semester,
                status__in=ACTIVE_REG_STATUSES,
            ).values_list("course_offering__course_id", flat=True)
        )
        for link in prereqs:
            req = link.prerequisite_course
            if link.relation_type == CoursePrerequisite.RelationType.COREQUISITE:
                satisfied = req.pk in passed or req.pk in current_course_ids
            else:
                gp = passed.get(req.pk)
                satisfied = gp is not None and gp >= (link.min_grade_point or Decimal("0.00"))
            if not satisfied:
                msg = f"Missing {link.relation_type}: {req.course_code} ({req.title})."
                if allow_override:
                    warnings.append(msg)
                else:
                    errors.append(msg)

    # 7. Credit limit check
    current_credits = get_student_active_credits(student, offering.semester)
    projected = current_credits + offering.course.credit_hours
    if projected > max_credits:
        msg = (
            f"Credit limit exceeded ({projected} > max {max_credits} cr; "
            f"currently {current_credits} cr)."
        )
        if allow_override:
            warnings.append(msg)
        else:
            errors.append(msg)

    return errors, warnings


@transaction.atomic
def register_student_for_offering(
    *,
    request,
    student: Student,
    offering_id: int,
    allow_override: bool = False,
    override_reason: str = "",
) -> CourseRegistration:
    """Lock the offering row and atomically register the student if eligible."""
    offering = (
        CourseOffering.objects.select_for_update()
        .select_related("course", "semester")
        .get(pk=offering_id)
    )
    errors, warnings = validate_registration_eligibility(
        student, offering, allow_override=allow_override
    )
    if errors:
        raise ValidationError(" ".join(errors))

    require_approval = bool(get_setting("reg_require_approval", True))
    initial_status = (
        CourseRegistration.Status.APPROVED
        if allow_override or not require_approval
        else CourseRegistration.Status.PENDING
    )

    existing = CourseRegistration.objects.filter(
        student=student, course_offering=offering
    ).first()
    actor = request.user if request and request.user.is_authenticated else None
    now = timezone.now()

    if existing:
        # Re-enroll a previously dropped or rejected registration cleanly
        existing.status = initial_status
        existing.dropped_at = None
        existing.rejection_reason = ""
        existing.is_override = allow_override
        existing.override_reason = override_reason.strip() if allow_override else ""
        if initial_status == CourseRegistration.Status.APPROVED:
            existing.approved_by = actor
            existing.approved_at = now
        existing.save()
        reg = existing
    else:
        reg = CourseRegistration.objects.create(
            student=student,
            course_offering=offering,
            semester=offering.semester,
            status=initial_status,
            is_override=allow_override,
            override_reason=override_reason.strip() if allow_override else "",
            approved_by=actor if initial_status == CourseRegistration.Status.APPROVED else None,
            approved_at=now if initial_status == CourseRegistration.Status.APPROVED else None,
        )

    log_audit_event(
        action="registration.override_created" if allow_override else "registration.submitted",
        user=actor,
        request=request,
        entity_type="CourseRegistration",
        entity_id=reg.pk,
        description=(
            f"{student.student_id_number} registered for {offering.course.course_code} "
            f"[Sec {offering.section_code}] ({initial_status})."
        ),
        new_values={
            "status": initial_status,
            "is_override": allow_override,
            "warnings": warnings,
            "override_reason": reg.override_reason,
        },
    )
    return reg


@transaction.atomic
def approve_registration(*, request, reg: CourseRegistration) -> None:
    previous = reg.status
    reg.status = CourseRegistration.Status.APPROVED
    reg.approved_by = request.user
    reg.approved_at = timezone.now()
    reg.rejection_reason = ""
    reg.save(update_fields=["status", "approved_by", "approved_at", "rejection_reason", "updated_at"])
    log_audit_event(
        action="registration.approved",
        request=request,
        entity_type="CourseRegistration",
        entity_id=reg.pk,
        description=f"Approved {reg.student.student_id_number} for {reg.course_offering.course.course_code}.",
        old_values={"status": previous},
        new_values={"status": reg.status},
    )
    try:
        from apps.announcements.models import Notification
        from apps.announcements.services import notify_user

        notify_user(
            user=reg.student.user,
            title=f"Registration Approved: {reg.course_offering.course.course_code}",
            message=f"Your registration for {reg.course_offering.course.course_code} [Sec {reg.course_offering.section_code}] has been approved.",
            category=Notification.Category.REGISTRATION,
            reference_type="CourseRegistration",
            reference_id=reg.pk,
            link_url="/registration/my/",
        )
    except Exception:
        pass


@transaction.atomic
def reject_registration(*, request, reg: CourseRegistration, reason: str) -> None:
    previous = reg.status
    reg.status = CourseRegistration.Status.REJECTED
    reg.rejection_reason = reason.strip()
    reg.approved_by = request.user
    reg.approved_at = timezone.now()
    reg.save(update_fields=["status", "rejection_reason", "approved_by", "approved_at", "updated_at"])
    log_audit_event(
        action="registration.rejected",
        request=request,
        entity_type="CourseRegistration",
        entity_id=reg.pk,
        description=f"Rejected {reg.student.student_id_number} for {reg.course_offering.course.course_code}.",
        old_values={"status": previous},
        new_values={"status": reg.status, "reason": reg.rejection_reason},
    )
    try:
        from apps.announcements.models import Notification
        from apps.announcements.services import notify_user

        notify_user(
            user=reg.student.user,
            title=f"Registration Rejected: {reg.course_offering.course.course_code}",
            message=f"Your registration for {reg.course_offering.course.course_code} was rejected. Reason: {reg.rejection_reason}",
            category=Notification.Category.REGISTRATION,
            reference_type="CourseRegistration",
            reference_id=reg.pk,
            link_url="/registration/my/",
        )
    except Exception:
        pass


@transaction.atomic
def drop_registration(*, request, reg: CourseRegistration) -> None:
    if reg.status == CourseRegistration.Status.COMPLETED:
        raise ValidationError("Completed courses cannot be dropped.")
    previous = reg.status
    reg.status = CourseRegistration.Status.DROPPED
    reg.dropped_at = timezone.now()
    reg.save(update_fields=["status", "dropped_at", "updated_at"])
    log_audit_event(
        action="registration.dropped",
        request=request,
        entity_type="CourseRegistration",
        entity_id=reg.pk,
        description=f"Dropped {reg.course_offering.course.course_code} for {reg.student.student_id_number}.",
        old_values={"status": previous},
        new_values={"status": reg.status},
    )
