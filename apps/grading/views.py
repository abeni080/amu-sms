"""Views for grading scales, assessment setup, mark entry, approvals, publishing, and revisions."""
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.academics.models import CourseOffering
from apps.accounts.decorators import permission_required
from apps.instructors.services import is_user_assigned_to_offering
from apps.registration.models import CourseRegistration

from .models import (
    Assessment,
    AssessmentScore,
    Grade,
    GradeModificationHistory,
    GradingScale,
    StudentSemesterSummary,
)
from .services import (
    approve_offering_grades,
    get_default_grading_scale,
    get_offering_total_weight,
    modify_published_grade,
    publish_offering_grades,
    recompute_offering_grades,
    save_assessment_score,
    submit_offering_grades,
)


def _can_edit_offering(user, offering_id: int) -> bool:
    if user.has_perm_code("grading.approve") or user.has_perm_code("grading.publish"):
        return True
    return user.has_perm_code("grading.enter") and is_user_assigned_to_offering(user, offering_id)


@login_required
def grading_home_view(request):
    user = request.user
    if not (
        user.has_perm_code("grading.enter")
        or user.has_perm_code("grading.approve")
        or user.has_perm_code("grading.publish")
    ):
        raise PermissionDenied("You do not have access to grade management.")

    if user.has_perm_code("grading.approve") or user.has_perm_code("grading.publish"):
        offerings = CourseOffering.objects.select_related("course", "semester").order_by(
            "-semester__start_date", "course__course_code"
        )
    else:
        offerings = CourseOffering.objects.filter(
            instructor_assignments__instructor__user=user
        ).select_related("course", "semester").distinct()

    rows = []
    for off in offerings:
        total_w = get_offering_total_weight(off)
        submitted = Grade.objects.filter(registration__course_offering=off, status=Grade.Status.SUBMITTED).count()
        approved = Grade.objects.filter(registration__course_offering=off, status=Grade.Status.APPROVED).count()
        published = Grade.objects.filter(registration__course_offering=off, status=Grade.Status.PUBLISHED).count()
        rows.append(
            {
                "offering": off,
                "total_weight": total_w,
                "submitted": submitted,
                "approved": approved,
                "published": published,
            }
        )

    return render(
        request,
        "grading/offering_index.html",
        {
            "rows": rows,
            "default_scale": get_default_grading_scale(),
            "page_title": "Grade & Examination Management",
            "breadcrumb": "Grading / Offerings",
        },
    )


@login_required
def offering_gradebook_view(request, offering_id: int):
    offering = get_object_or_404(
        CourseOffering.objects.select_related("course", "semester"), pk=offering_id
    )
    if not _can_edit_offering(request.user, offering.pk):
        raise PermissionDenied("You are not assigned to grade this course offering.")

    assessments = list(offering.assessments.all().order_by("category", "title"))
    total_weight = get_offering_total_weight(offering)
    regs = list(
        CourseRegistration.objects.filter(
            course_offering=offering,
            status__in=[CourseRegistration.Status.APPROVED, CourseRegistration.Status.COMPLETED],
        )
        .select_related("student__user")
        .order_by("student__student_id_number")
    )

    scores_map = {
        (s.registration_id, s.assessment_id): s.score
        for s in AssessmentScore.objects.filter(assessment__course_offering=offering)
    }
    grades_map = {
        g.registration_id: g
        for g in Grade.objects.filter(registration__course_offering=offering)
    }

    matrix = []
    for reg in regs:
        matrix.append(
            {
                "registration": reg,
                "cells": [
                    {"assessment": a, "score": scores_map.get((reg.pk, a.pk))}
                    for a in assessments
                ],
                "grade": grades_map.get(reg.pk),
            }
        )

    return render(
        request,
        "grading/gradebook.html",
        {
            "offering": offering,
            "assessments": assessments,
            "categories": Assessment.Category.choices,
            "total_weight": total_weight,
            "matrix": matrix,
            "can_enter": request.user.has_perm_code("grading.enter") or request.user.has_perm_code("grading.publish"),
            "can_approve": request.user.has_perm_code("grading.approve"),
            "can_publish": request.user.has_perm_code("grading.publish"),
            "page_title": f"Gradebook: {offering.course.course_code} [Sec {offering.section_code}]",
            "breadcrumb": f"Grading / {offering.course.course_code}",
        },
    )


@require_POST
@login_required
def assessment_add_view(request, offering_id: int):
    offering = get_object_or_404(CourseOffering, pk=offering_id)
    if not _can_edit_offering(request.user, offering.pk):
        raise PermissionDenied("Not authorized to configure assessments for this offering.")
    try:
        max_score = Decimal(request.POST.get("max_score", "0"))
        weight = Decimal(request.POST.get("weight_percent", "0"))
        title = request.POST.get("title", "").strip()
        category = request.POST.get("category", Assessment.Category.ASSIGNMENT)
        if not title or max_score <= 0 or weight <= 0:
            raise ValidationError("Provide a valid title, max score (>0), and weight (>0).")
        if get_offering_total_weight(offering) + weight > Decimal("100.00"):
            raise ValidationError("Total assessment weight cannot exceed 100.00%.")
        Assessment.objects.create(
            course_offering=offering,
            title=title,
            category=category,
            max_score=max_score,
            weight_percent=weight,
            created_by=request.user,
        )
        messages.success(request, f"Assessment '{title}' added.")
    except (InvalidOperation, ValidationError) as exc:
        messages.error(request, str(exc))
    return redirect("grading:gradebook", offering_id=offering.pk)


@require_POST
@login_required
def save_marks_view(request, offering_id: int):
    offering = get_object_or_404(CourseOffering, pk=offering_id)
    if not _can_edit_offering(request.user, offering.pk):
        raise PermissionDenied("Not authorized to enter marks for this offering.")

    assessments = {a.pk: a for a in offering.assessments.all()}
    regs = {
        r.pk: r
        for r in CourseRegistration.objects.filter(
            course_offering=offering,
            status__in=[CourseRegistration.Status.APPROVED, CourseRegistration.Status.COMPLETED],
        )
    }

    saved = 0
    errors = []
    for key, raw_val in request.POST.items():
        if not key.startswith("score_") or raw_val.strip() == "":
            continue
        try:
            _, reg_id_s, ass_id_s = key.split("_")
            reg = regs.get(int(reg_id_s))
            ass = assessments.get(int(ass_id_s))
            if not (reg and ass):
                continue
            save_assessment_score(
                request=request,
                assessment=ass,
                registration=reg,
                score_value=Decimal(raw_val.strip()),
                reason="Gradebook mark entry",
            )
            saved += 1
        except (ValueError, InvalidOperation, ValidationError) as exc:
            errors.append(str(exc))

    if errors:
        messages.error(request, "; ".join(errors[:3]))
    if saved:
        messages.success(request, f"Saved {saved} mark(s).")
    return redirect("grading:gradebook", offering_id=offering.pk)


@require_POST
@login_required
def compute_grades_view(request, offering_id: int):
    offering = get_object_or_404(CourseOffering, pk=offering_id)
    if not _can_edit_offering(request.user, offering.pk):
        raise PermissionDenied
    try:
        grades = recompute_offering_grades(offering)
        messages.success(request, f"Calculated {len(grades)} course grade(s).")
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    return redirect("grading:gradebook", offering_id=offering.pk)


@require_POST
@login_required
def submit_grades_view(request, offering_id: int):
    offering = get_object_or_404(CourseOffering, pk=offering_id)
    if not _can_edit_offering(request.user, offering.pk):
        raise PermissionDenied
    try:
        count = submit_offering_grades(request=request, offering=offering)
        messages.success(request, f"Submitted {count} grade(s) for review.")
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    return redirect("grading:gradebook", offering_id=offering.pk)


@require_POST
@permission_required("grading.approve")
def approve_grades_view(request, offering_id: int):
    offering = get_object_or_404(CourseOffering, pk=offering_id)
    count = approve_offering_grades(request=request, offering=offering)
    messages.success(request, f"Approved {count} grade(s).")
    return redirect("grading:gradebook", offering_id=offering.pk)


@require_POST
@permission_required("grading.publish")
def publish_grades_view(request, offering_id: int):
    offering = get_object_or_404(CourseOffering, pk=offering_id)
    count = publish_offering_grades(request=request, offering=offering)
    messages.success(request, f"Published {count} grade(s) and recalculated GPA/CGPA.")
    return redirect("grading:gradebook", offering_id=offering.pk)


@require_POST
@permission_required("grading.publish")
def revise_grade_view(request, grade_id: int):
    grade = get_object_or_404(Grade.objects.select_related("registration__course_offering"), pk=grade_id)
    offering_id = grade.registration.course_offering_id
    reason = request.POST.get("reason", "").strip()
    special_mark = request.POST.get("special_mark", "").strip()
    raw_score = request.POST.get("new_total_score", "0").strip()
    try:
        score = Decimal(raw_score) if not special_mark else Decimal("0")
        modify_published_grade(
            request=request,
            grade=grade,
            new_total_score=score,
            reason=reason,
            special_mark=special_mark,
        )
        messages.success(request, "Published grade revised and GPA/CGPA recalculated.")
    except (InvalidOperation, ValidationError) as exc:
        messages.error(request, str(exc))
    return redirect("grading:gradebook", offering_id=offering_id)


@permission_required("grading.approve")
def grading_scales_view(request):
    scales = GradingScale.objects.prefetch_related("entries")
    return render(
        request,
        "grading/scales.html",
        {
            "scales": scales,
            "page_title": "Configurable Grading Scales",
            "breadcrumb": "Grading / Scales",
        },
    )


@permission_required("grading.approve")
def grade_history_view(request):
    history = GradeModificationHistory.objects.select_related(
        "registration__student__user", "registration__course_offering__course", "modified_by"
    )[:100]
    return render(
        request,
        "grading/history.html",
        {
            "history": history,
            "page_title": "Grade Modification History",
            "breadcrumb": "Grading / Audit History",
        },
    )


@permission_required("grading.view_own")
def my_results_view(request):
    """Student-only published results view (never exposes draft/submitted/approved grades)."""
    from apps.students.models import Student

    student = Student.objects.filter(user=request.user).select_related("department", "program").first()
    semester_blocks = []
    summaries = []
    chart_payload = {"labels": [], "gpa": [], "cgpa": [], "max_gpa": 4.0}
    latest_summary = None

    if student:
        summaries = list(
            StudentSemesterSummary.objects.filter(student=student)
            .select_related("semester", "semester__academic_year", "grading_scale")
            .order_by("semester__start_date", "semester__term_number")
        )
        latest_summary = summaries[-1] if summaries else None
        summary_by_sem = {s.semester_id: s for s in summaries}

        published_grades = (
            Grade.objects.filter(
                registration__student=student,
                status__in=[Grade.Status.PUBLISHED, Grade.Status.LOCKED],
            )
            .select_related(
                "registration__semester",
                "registration__semester__academic_year",
                "registration__course_offering__course",
            )
            .order_by(
                "-registration__semester__start_date",
                "registration__course_offering__course__course_code",
            )
        )

        grouped: dict[int, tuple] = {}
        for g in published_grades:
            sem = g.registration.semester
            if sem.pk not in grouped:
                grouped[sem.pk] = (sem, [])
            grouped[sem.pk][1].append(g)

        for sem_id, (sem, grade_list) in grouped.items():
            semester_blocks.append(
                {
                    "semester": sem,
                    "grades": grade_list,
                    "summary": summary_by_sem.get(sem_id),
                }
            )

        chart_payload = {
            "labels": [s.semester.name for s in summaries],
            "gpa": [float(s.semester_gpa) for s in summaries],
            "cgpa": [float(s.cgpa) for s in summaries],
            "max_gpa": float(latest_summary.grading_scale.max_gpa_point)
            if latest_summary and latest_summary.grading_scale
            else 4.0,
        }

    return render(
        request,
        "grading/my_results.html",
        {
            "student": student,
            "semester_blocks": semester_blocks,
            "latest_summary": latest_summary,
            "gpa_chart_data": chart_payload,
            "page_title": "My Academic Results",
            "breadcrumb": "Academics / Published Grades & GPA",
        },
    )
