"""Configurable grade calculation, GPA/CGPA engine, workflow transitions, and grade history."""
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.academics.models import CourseOffering, Semester
from apps.accounts.services import log_audit_event
from apps.core.services import get_setting
from apps.registration.models import CourseRegistration
from apps.students.models import Student

from .models import (
    Assessment,
    AssessmentScore,
    Grade,
    GradeModificationHistory,
    GradingScale,
    GradingScaleEntry,
    StudentSemesterSummary,
)

TWO_DP = Decimal("0.01")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def get_default_grading_scale() -> Optional[GradingScale]:
    scale = GradingScale.objects.filter(is_default=True, is_active=True).first()
    if scale:
        return scale
    return GradingScale.objects.filter(is_active=True).first()


def get_offering_total_weight(offering: CourseOffering) -> Decimal:
    total = Assessment.objects.filter(course_offering=offering).aggregate(
        total=Sum("weight_percent")
    )["total"]
    return total if total is not None else Decimal("0.00")


def resolve_grade_entry(total_score: Decimal, scale: GradingScale) -> Optional[GradingScaleEntry]:
    rounded = _q2(total_score)
    return (
        scale.entries.filter(min_score__lte=rounded, max_score__gte=rounded)
        .order_by("-min_score")
        .first()
    )


def compute_weighted_total(registration: CourseRegistration) -> Decimal:
    """Compute SUM((score / max_score) * weight_percent) using exact Decimal arithmetic."""
    scores = AssessmentScore.objects.filter(registration=registration).select_related("assessment")
    total = Decimal("0.00")
    for s in scores:
        a = s.assessment
        if a.max_score > 0:
            total += (s.score / a.max_score) * a.weight_percent
    return _q2(total)


@transaction.atomic
def save_assessment_score(
    *,
    request,
    assessment: Assessment,
    registration: CourseRegistration,
    score_value: Decimal,
    remarks: str = "",
    reason: str = "Mark entry",
) -> AssessmentScore:
    if registration.course_offering_id != assessment.course_offering_id:
        raise ValidationError("Registration does not belong to this assessment's offering.")
    if score_value < Decimal("0") or score_value > assessment.max_score:
        raise ValidationError(
            f"Score must be between 0 and {assessment.max_score}."
        )

    existing_grade = Grade.objects.filter(registration=registration).first()
    if existing_grade and existing_grade.status in (Grade.Status.PUBLISHED, Grade.Status.LOCKED):
        raise ValidationError(
            "Final grade is already published/locked. Use authorized post-publish revision."
        )

    actor = request.user if request and request.user.is_authenticated else None
    existing_score = AssessmentScore.objects.filter(
        assessment=assessment, registration=registration
    ).first()

    if existing_score:
        prev = {"score": str(existing_score.score), "remarks": existing_score.remarks}
        existing_score.score = _q2(score_value)
        existing_score.remarks = remarks.strip()
        existing_score.updated_by = actor
        existing_score.full_clean()
        existing_score.save()
        score_obj = existing_score
        if prev["score"] != str(score_obj.score):
            GradeModificationHistory.objects.create(
                entity_type="AssessmentScore",
                entity_id=score_obj.pk,
                registration=registration,
                previous_value=prev,
                new_value={"score": str(score_obj.score), "remarks": score_obj.remarks},
                reason=reason.strip() or "Score updated",
                modified_by=actor,
            )
    else:
        score_obj = AssessmentScore.objects.create(
            assessment=assessment,
            registration=registration,
            score=_q2(score_value),
            remarks=remarks.strip(),
            entered_by=actor,
            updated_by=actor,
        )
        GradeModificationHistory.objects.create(
            entity_type="AssessmentScore",
            entity_id=score_obj.pk,
            registration=registration,
            previous_value=None,
            new_value={"score": str(score_obj.score), "remarks": score_obj.remarks},
            reason=reason.strip() or "Initial mark entry",
            modified_by=actor,
        )
    return score_obj


@transaction.atomic
def recompute_offering_grades(offering: CourseOffering, scale: Optional[GradingScale] = None) -> list[Grade]:
    scale = scale or get_default_grading_scale()
    if not scale:
        raise ValidationError("No active grading scale is configured.")

    total_weight = get_offering_total_weight(offering)
    if total_weight != Decimal("100.00"):
        raise ValidationError(
            f"Assessment weights must total 100.00% before calculating grades (currently {total_weight}%)."
        )

    regs = CourseRegistration.objects.filter(
        course_offering=offering,
        status__in=[CourseRegistration.Status.APPROVED, CourseRegistration.Status.COMPLETED],
    ).select_related("student")

    results = []
    for reg in regs:
        existing = Grade.objects.filter(registration=reg).first()
        if existing and existing.status in (Grade.Status.PUBLISHED, Grade.Status.LOCKED):
            results.append(existing)
            continue

        total = compute_weighted_total(reg)
        entry = resolve_grade_entry(total, scale)
        letter = entry.letter_grade if entry else ""
        gp = entry.grade_point if entry else None

        grade, _ = Grade.objects.update_or_create(
            registration=reg,
            defaults={
                "grading_scale": scale,
                "total_score": total,
                "letter_grade": letter,
                "grade_point": gp,
                "special_mark": Grade.SpecialMark.NONE,
            },
        )
        results.append(grade)
    return results


@transaction.atomic
def submit_offering_grades(*, request, offering: CourseOffering) -> int:
    grades = recompute_offering_grades(offering)
    now = timezone.now()
    count = 0
    for g in grades:
        if g.status == Grade.Status.DRAFT:
            g.status = Grade.Status.SUBMITTED
            g.submitted_at = now
            g.save(update_fields=["status", "submitted_at", "updated_at"])
            count += 1
    log_audit_event(
        action="grading.submitted",
        request=request,
        entity_type="CourseOffering",
        entity_id=offering.pk,
        description=f"Submitted {count} grade(s) for {offering}.",
    )
    return count


@transaction.atomic
def approve_offering_grades(*, request, offering: CourseOffering) -> int:
    now = timezone.now()
    qs = Grade.objects.filter(
        registration__course_offering=offering, status=Grade.Status.SUBMITTED
    )
    count = qs.update(status=Grade.Status.APPROVED, approved_by=request.user, approved_at=now)
    log_audit_event(
        action="grading.approved",
        request=request,
        entity_type="CourseOffering",
        entity_id=offering.pk,
        description=f"Approved {count} grade(s) for {offering}.",
    )
    return count


@transaction.atomic
def publish_offering_grades(*, request, offering: CourseOffering) -> int:
    now = timezone.now()
    grades = list(
        Grade.objects.filter(
            registration__course_offering=offering,
            status__in=[Grade.Status.APPROVED],
        ).select_related("registration__student")
    )
    affected_students: dict[int, Student] = {}
    for g in grades:
        g.status = Grade.Status.PUBLISHED
        g.published_by = request.user
        g.published_at = now
        g.save(update_fields=["status", "published_by", "published_at", "updated_at"])
        reg = g.registration
        reg.status = CourseRegistration.Status.COMPLETED
        reg.save(update_fields=["status", "updated_at"])
        affected_students[reg.student_id] = reg.student

    for student in affected_students.values():
        recalculate_student_summaries(student)
        try:
            from apps.announcements.models import Notification
            from apps.announcements.services import notify_user

            notify_user(
                user=student.user,
                title=f"Grade Published: {offering.course.course_code}",
                message=f"Your final grade for {offering.course.course_code} ({offering.semester.name}) has been published.",
                category=Notification.Category.GRADE,
                reference_type="CourseOffering",
                reference_id=offering.pk,
                link_url="/grading/my-results/",
            )
        except Exception:
            pass

    log_audit_event(
        action="grading.published",
        request=request,
        entity_type="CourseOffering",
        entity_id=offering.pk,
        description=f"Published {len(grades)} grade(s) for {offering} and recalculated GPA/CGPA.",
    )
    return len(grades)


@transaction.atomic
def modify_published_grade(
    *,
    request,
    grade: Grade,
    new_total_score: Decimal,
    reason: str,
    special_mark: str = "",
) -> Grade:
    """Authorized post-publish revision with mandatory reason and immutable audit trail."""
    if not reason or not reason.strip():
        raise ValidationError("A clear reason is mandatory to revise a published grade.")

    prev = {
        "total_score": str(grade.total_score) if grade.total_score is not None else None,
        "letter_grade": grade.letter_grade,
        "grade_point": str(grade.grade_point) if grade.grade_point is not None else None,
        "special_mark": grade.special_mark,
    }

    if special_mark:
        grade.special_mark = special_mark
        grade.letter_grade = special_mark
        grade.grade_point = None
        grade.total_score = None
    else:
        entry = resolve_grade_entry(new_total_score, grade.grading_scale)
        if not entry:
            raise ValidationError("Total score does not match any entry in the pinned grading scale.")
        grade.special_mark = ""
        grade.total_score = _q2(new_total_score)
        grade.letter_grade = entry.letter_grade
        grade.grade_point = entry.grade_point

    grade.save()

    new_val = {
        "total_score": str(grade.total_score) if grade.total_score is not None else None,
        "letter_grade": grade.letter_grade,
        "grade_point": str(grade.grade_point) if grade.grade_point is not None else None,
        "special_mark": grade.special_mark,
    }
    GradeModificationHistory.objects.create(
        entity_type="Grade",
        entity_id=grade.pk,
        registration=grade.registration,
        previous_value=prev,
        new_value=new_val,
        reason=reason.strip(),
        modified_by=request.user if request and request.user.is_authenticated else None,
    )
    log_audit_event(
        action="grading.published_grade_revised",
        request=request,
        entity_type="Grade",
        entity_id=grade.pk,
        description=f"Revised published grade for {grade.registration.student.student_id_number}.",
        old_values=prev,
        new_values=new_val,
    )
    recalculate_student_summaries(grade.registration.student)
    return grade


@transaction.atomic
def recalculate_student_summaries(student: Student) -> list[StudentSemesterSummary]:
    """Chronologically calculate GPA and cumulative CGPA from published/locked grades."""
    probation_threshold = Decimal(str(get_setting("gpa_probation_threshold", "2.00")))

    grades = (
        Grade.objects.filter(
            registration__student=student,
            status__in=[Grade.Status.PUBLISHED, Grade.Status.LOCKED],
        )
        .select_related(
            "registration__semester",
            "registration__course_offering__course",
            "grading_scale",
        )
        .order_by("registration__semester__start_date", "registration__course_offering__course__course_code")
    )

    by_semester: dict[int, tuple[Semester, list[Grade]]] = {}
    for g in grades:
        sem = g.registration.semester
        if sem.pk not in by_semester:
            by_semester[sem.pk] = (sem, [])
        by_semester[sem.pk][1].append(g)

    cum_attempted = Decimal("0.00")
    cum_earned = Decimal("0.00")
    cum_points = Decimal("0.00")
    summaries = []

    ordered_semesters = sorted(by_semester.values(), key=lambda pair: (pair[0].start_date, pair[0].term_number))
    for sem, sem_grades in ordered_semesters:
        sem_attempted = Decimal("0.00")
        sem_earned = Decimal("0.00")
        sem_points = Decimal("0.00")
        scale = sem_grades[0].grading_scale

        for g in sem_grades:
            if g.special_mark:
                continue
            cr = Decimal(str(g.registration.course_offering.course.credit_hours))
            entry = g.grading_scale.entries.filter(letter_grade=g.letter_grade).first()
            counts_in_gpa = entry.counts_in_gpa if entry else True
            is_passing = entry.is_passing if entry else ((g.grade_point or Decimal("0")) > Decimal("0"))

            if counts_in_gpa and g.grade_point is not None:
                sem_attempted += cr
                sem_points += cr * g.grade_point
            if is_passing:
                sem_earned += cr

        sem_gpa = _q2(sem_points / sem_attempted) if sem_attempted > 0 else Decimal("0.00")
        cum_attempted += sem_attempted
        cum_earned += sem_earned
        cum_points += sem_points
        cgpa = _q2(cum_points / cum_attempted) if cum_attempted > 0 else Decimal("0.00")

        standing = "Good Standing" if cgpa >= probation_threshold or cum_attempted == 0 else "Academic Warning / Probation"

        summary, _ = StudentSemesterSummary.objects.update_or_create(
            student=student,
            semester=sem,
            defaults={
                "grading_scale": scale,
                "semester_credits_attempted": _q2(sem_attempted),
                "semester_credits_earned": _q2(sem_earned),
                "semester_grade_points": _q2(sem_points),
                "semester_gpa": sem_gpa,
                "cumulative_credits_attempted": _q2(cum_attempted),
                "cumulative_credits_earned": _q2(cum_earned),
                "cumulative_grade_points": _q2(cum_points),
                "cgpa": cgpa,
                "standing_status": standing,
            },
        )
        summaries.append(summary)

    return summaries
