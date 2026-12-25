"""Instructor management and teaching assignment views."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.academics.models import CourseOffering, Department
from apps.accounts.decorators import permission_required
from apps.accounts.models import User
from apps.accounts.services import log_audit_event

from .models import Instructor, InstructorAssignment
from .services import create_instructor_with_account


@permission_required("instructors.view")
def instructor_list_view(request):
    query = request.GET.get("q", "").strip()
    dept_id = request.GET.get("department", "").strip()
    qs = Instructor.objects.select_related("user", "department").annotate(
        assignment_count=Count("teaching_assignments")
    ).order_by("employee_id")
    if query:
        qs = qs.filter(
            Q(employee_id__icontains=query)
            | Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(user__email__icontains=query)
        )
    if dept_id.isdigit():
        qs = qs.filter(department_id=int(dept_id))
    return render(
        request,
        "instructors/instructor_list.html",
        {
            "instructors": qs,
            "departments": Department.objects.all(),
            "query": query,
            "selected_dept": dept_id,
            "can_manage": request.user.has_perm_code("instructors.manage"),
            "page_title": "Instructors",
            "breadcrumb": "Instructors / Directory",
        },
    )


@permission_required("instructors.manage")
def instructor_add_view(request):
    departments = Department.objects.filter(is_active=True)
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        email = request.POST.get("email", "").strip()
        first_name = request.POST.get("first_name", "").strip()
        last_name = request.POST.get("last_name", "").strip()
        dept_id = request.POST.get("department", "")
        if not (username and email and first_name and last_name and dept_id.isdigit()):
            messages.error(request, "All required fields must be completed.")
        elif User.objects.filter(Q(username__iexact=username) | Q(email__iexact=email)).exists():
            messages.error(request, "Username or email is already registered.")
        else:
            dept = get_object_or_404(Department, pk=int(dept_id))
            instructor, temp_pw = create_instructor_with_account(
                request=request,
                user_data={
                    "username": username,
                    "email": email,
                    "first_name": first_name,
                    "middle_name": request.POST.get("middle_name", ""),
                    "last_name": last_name,
                    "phone": request.POST.get("phone", ""),
                },
                instructor_data={
                    "department": dept,
                    "academic_rank": request.POST.get("academic_rank", "Lecturer"),
                    "specialization": request.POST.get("specialization", ""),
                    "office_location": request.POST.get("office_location", ""),
                },
            )
            request.session["new_instructor_creds"] = {
                "employee_id": instructor.employee_id,
                "username": username,
                "temp_password": temp_pw,
            }
            messages.success(request, f"Instructor {instructor.employee_id} registered.")
            return redirect("instructors:detail", pk=instructor.pk)

    return render(
        request,
        "instructors/instructor_form.html",
        {
            "departments": departments,
            "page_title": "Register Instructor",
            "breadcrumb": "Instructors / Register",
        },
    )


@permission_required("instructors.view")
def instructor_detail_view(request, pk: int):
    instructor = get_object_or_404(
        Instructor.objects.select_related("user", "department"), pk=pk
    )
    assignments = instructor.teaching_assignments.select_related(
        "course_offering__course", "course_offering__semester"
    )
    offerings = CourseOffering.objects.select_related("course", "semester").order_by(
        "-semester__start_date", "course__course_code"
    )
    creds = request.session.pop("new_instructor_creds", None)
    if creds and creds.get("employee_id") != instructor.employee_id:
        creds = None

    return render(
        request,
        "instructors/instructor_detail.html",
        {
            "instructor": instructor,
            "assignments": assignments,
            "offerings": offerings,
            "assignment_roles": InstructorAssignment.AssignmentRole.choices,
            "one_time_creds": creds,
            "can_manage": request.user.has_perm_code("instructors.manage"),
            "page_title": instructor.user.full_display_name,
            "breadcrumb": f"Instructors / {instructor.employee_id}",
        },
    )


@require_POST
@permission_required("instructors.manage")
def assign_offering_view(request, pk: int):
    instructor = get_object_or_404(Instructor, pk=pk)
    offering_id = request.POST.get("course_offering", "")
    role_code = request.POST.get("assignment_role", InstructorAssignment.AssignmentRole.LEAD)
    if offering_id.isdigit():
        offering = get_object_or_404(CourseOffering, pk=int(offering_id))
        try:
            InstructorAssignment.objects.create(
                instructor=instructor,
                course_offering=offering,
                assignment_role=role_code,
                assigned_by=request.user,
            )
            log_audit_event(
                action="instructors.assigned",
                request=request,
                entity_type="Instructor",
                entity_id=instructor.pk,
                description=f"Assigned {instructor.employee_id} to {offering}.",
            )
            messages.success(request, f"Assigned to {offering}.")
        except IntegrityError:
            messages.warning(request, "Already assigned to this course offering.")
    return redirect("instructors:detail", pk=pk)


@require_POST
@permission_required("instructors.manage")
def remove_assignment_view(request, assignment_pk: int):
    assignment = get_object_or_404(InstructorAssignment.objects.select_related("instructor"), pk=assignment_pk)
    inst_pk = assignment.instructor_id
    assignment.delete()
    log_audit_event(
        action="instructors.assignment_removed",
        request=request,
        entity_type="Instructor",
        entity_id=inst_pk,
        description=f"Removed teaching assignment #{assignment_pk}.",
    )
    messages.info(request, "Teaching assignment removed.")
    return redirect("instructors:detail", pk=inst_pk)


@login_required
def my_teaching_view(request):
    instructor = Instructor.objects.filter(user=request.user).first()
    assignments = []
    if instructor:
        assignments = instructor.teaching_assignments.select_related(
            "course_offering__course", "course_offering__semester"
        ).order_by("-course_offering__semester__start_date", "course_offering__course__course_code")
    return render(
        request,
        "instructors/my_courses.html",
        {
            "instructor": instructor,
            "assignments": assignments,
            "page_title": "My Assigned Courses",
            "breadcrumb": "Teaching / Assigned Offerings",
        },
    )
