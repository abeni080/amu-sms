"""Views for student self-registration and authorized approval/override queues."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.academics.models import CourseOffering, Department, Semester
from apps.accounts.decorators import permission_required
from apps.students.models import Student

from .models import CourseRegistration
from .services import (
    ACTIVE_REG_STATUSES,
    approve_registration,
    drop_registration,
    get_credit_limits,
    get_student_active_credits,
    register_student_for_offering,
    reject_registration,
    validate_registration_eligibility,
)


@login_required
def registration_home_view(request):
    if request.user.has_perm_code("registration.approve"):
        return redirect("registration:manage")
    if request.user.has_perm_code("registration.self"):
        return redirect("registration:my_courses")
    raise PermissionDenied("You do not have access to course registration.")


@permission_required("registration.self")
def my_registration_view(request):
    student = Student.objects.filter(user=request.user).select_related("department", "program").first()
    active_semester = Semester.objects.filter(status=Semester.Status.ACTIVE).select_related("academic_year").first()
    min_credits, max_credits = get_credit_limits()

    if not student:
        return render(
            request,
            "registration/my_courses.html",
            {
                "student": None,
                "active_semester": active_semester,
                "page_title": "Course Registration",
                "breadcrumb": "Registration / My Courses",
            },
        )

    my_regs = []
    available_offerings = []
    current_credits = 0
    credit_percent = 0

    if active_semester:
        my_regs = (
            CourseRegistration.objects.filter(student=student, semester=active_semester)
            .exclude(status=CourseRegistration.Status.DROPPED)
            .select_related("course_offering__course", "semester")
            .order_by("course_offering__course__course_code")
        )
        current_credits = get_student_active_credits(student, active_semester)
        credit_percent = min(100, int((float(current_credits) / float(max_credits)) * 100)) if max_credits else 0

        offerings = (
            CourseOffering.objects.filter(semester=active_semester)
            .select_related("course", "course__department", "semester")
            .annotate(
                active_count=Count(
                    "registrations",
                    filter=Q(registrations__status__in=ACTIVE_REG_STATUSES),
                )
            )
            .order_by("course__course_code", "section_code")
        )
        for off in offerings:
            errors, _ = validate_registration_eligibility(student, off, allow_override=False)
            available_offerings.append(
                {
                    "offering": off,
                    "enrolled_count": off.active_count,
                    "eligible": len(errors) == 0,
                    "errors": errors,
                }
            )

    return render(
        request,
        "registration/my_courses.html",
        {
            "student": student,
            "active_semester": active_semester,
            "my_regs": my_regs,
            "available_offerings": available_offerings,
            "current_credits": current_credits,
            "min_credits": min_credits,
            "max_credits": max_credits,
            "credit_percent": credit_percent,
            "page_title": "Course Registration",
            "breadcrumb": "Registration / My Courses",
        },
    )


@require_POST
@permission_required("registration.self")
def enroll_view(request, offering_id: int):
    student = get_object_or_404(Student, user=request.user)
    try:
        reg = register_student_for_offering(
            request=request, student=student, offering_id=offering_id, allow_override=False
        )
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        messages.success(
            request,
            f"Submitted registration for {reg.course_offering.course.course_code} "
            f"[Sec {reg.course_offering.section_code}] ({reg.get_status_display()}).",
        )
    return redirect("registration:my_courses")


@require_POST
@login_required
def drop_view(request, reg_id: int):
    reg = get_object_or_404(
        CourseRegistration.objects.select_related("student", "course_offering__course"),
        pk=reg_id,
    )
    can_approve = request.user.has_perm_code("registration.approve")
    is_owner = reg.student.user_id == request.user.pk
    if not (is_owner or can_approve):
        raise PermissionDenied("You cannot drop another student's registration.")

    try:
        drop_registration(request=request, reg=reg)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        messages.info(request, f"Dropped {reg.course_offering.course.course_code}.")

    if request.POST.get("next") == "manage" and can_approve:
        return redirect("registration:manage")
    return redirect("registration:my_courses")


@permission_required("registration.approve")
def manage_registrations_view(request):
    status = request.GET.get("status", "").strip()
    semester_id = request.GET.get("semester", "").strip()
    dept_id = request.GET.get("department", "").strip()
    query = request.GET.get("q", "").strip()

    qs = CourseRegistration.objects.select_related(
        "student__user", "student__department", "course_offering__course", "semester"
    ).order_by("-registered_at")
    if status:
        qs = qs.filter(status=status)
    if semester_id.isdigit():
        qs = qs.filter(semester_id=int(semester_id))
    if dept_id.isdigit():
        qs = qs.filter(student__department_id=int(dept_id))
    if query:
        qs = qs.filter(
            Q(student__student_id_number__icontains=query)
            | Q(student__user__first_name__icontains=query)
            | Q(student__user__last_name__icontains=query)
            | Q(course_offering__course__course_code__icontains=query)
        )

    pending_count = CourseRegistration.objects.filter(status=CourseRegistration.Status.PENDING).count()
    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "registration/manage_list.html",
        {
            "page_obj": page_obj,
            "pending_count": pending_count,
            "statuses": CourseRegistration.Status.choices,
            "semesters": Semester.objects.select_related("academic_year"),
            "departments": Department.objects.all(),
            "selected_status": status,
            "selected_semester": semester_id,
            "selected_dept": dept_id,
            "query": query,
            "page_title": "Registration Approvals",
            "breadcrumb": "Registration / Approval Queue",
        },
    )


@require_POST
@permission_required("registration.approve")
def approve_view(request, reg_id: int):
    reg = get_object_or_404(CourseRegistration.objects.select_related("student", "course_offering__course"), pk=reg_id)
    approve_registration(request=request, reg=reg)
    messages.success(request, f"Approved {reg.student.student_id_number} for {reg.course_offering.course.course_code}.")
    return redirect("registration:manage")


@require_POST
@permission_required("registration.approve")
def reject_view(request, reg_id: int):
    reg = get_object_or_404(CourseRegistration.objects.select_related("student", "course_offering__course"), pk=reg_id)
    reason = request.POST.get("reason", "").strip() or "Rejected by authorized reviewer."
    reject_registration(request=request, reg=reg, reason=reason)
    messages.warning(request, f"Rejected {reg.student.student_id_number} for {reg.course_offering.course.course_code}.")
    return redirect("registration:manage")


@permission_required("registration.approve")
def override_enroll_view(request):
    students = Student.objects.active().select_related("user").order_by("student_id_number")
    offerings = CourseOffering.objects.select_related("course", "semester").order_by("-semester__start_date", "course__course_code")

    if request.method == "POST":
        student_id = request.POST.get("student")
        offering_id = request.POST.get("offering")
        reason = request.POST.get("override_reason", "").strip()
        if not (student_id and offering_id and reason):
            messages.error(request, "Student, course offering, and override reason are all required.")
        else:
            student = get_object_or_404(Student, pk=int(student_id))
            try:
                reg = register_student_for_offering(
                    request=request,
                    student=student,
                    offering_id=int(offering_id),
                    allow_override=True,
                    override_reason=reason,
                )
            except ValidationError as exc:
                messages.error(request, " ".join(exc.messages))
            else:
                messages.success(request, f"Override enrollment completed for {student.student_id_number} in {reg.course_offering.course.course_code}.")
                return redirect("registration:manage")

    return render(
        request,
        "registration/override_form.html",
        {
            "students": students,
            "offerings": offerings,
            "page_title": "Override Registration",
            "breadcrumb": "Registration / Override",
        },
    )
