"""Views for Academic Structure, Calendar, Courses, Prerequisites, and Offerings."""
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.decorators import permission_required
from apps.accounts.services import log_audit_event

from .forms import (
    AcademicYearForm,
    CollegeForm,
    CourseForm,
    CourseOfferingForm,
    CoursePrerequisiteForm,
    DepartmentForm,
    ProgramCourseForm,
    ProgramForm,
    SemesterForm,
)
from .models import (
    AcademicYear,
    College,
    Course,
    CourseOffering,
    CoursePrerequisite,
    Department,
    Program,
    ProgramCourse,
    Semester,
)
from .services import activate_semester, set_current_academic_year


@permission_required("academics.view")
def overview_view(request):
    context = {
        "page_title": "Academic Structure",
        "breadcrumb": "Academics / Overview",
        "college_count": College.objects.count(),
        "dept_count": Department.objects.count(),
        "program_count": Program.objects.count(),
        "course_count": Course.objects.count(),
        "year_count": AcademicYear.objects.count(),
        "offering_count": CourseOffering.objects.count(),
        "active_semester": Semester.objects.filter(status=Semester.Status.ACTIVE)
        .select_related("academic_year")
        .first(),
        "can_manage": request.user.has_perm_code("academics.manage"),
    }
    return render(request, "academics/overview.html", context)


# ---------- Colleges ----------
@permission_required("academics.view")
def college_list_view(request):
    colleges = College.objects.annotate(dept_count=Count("departments"))
    return render(
        request,
        "academics/college_list.html",
        {
            "colleges": colleges,
            "can_manage": request.user.has_perm_code("academics.manage"),
            "page_title": "Colleges / Institutes",
            "breadcrumb": "Academics / Colleges",
        },
    )


@permission_required("academics.manage")
def college_form_view(request, pk=None):
    instance = get_object_or_404(College, pk=pk) if pk else None
    form = CollegeForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_audit_event(
            action="academics.college_saved",
            request=request,
            entity_type="College",
            entity_id=obj.pk,
            description=f"{'Updated' if instance else 'Created'} college {obj.code}.",
        )
        messages.success(request, f"College '{obj.name}' saved.")
        return redirect("academics:college_list")
    return render(
        request,
        "academics/simple_form.html",
        {
            "form": form,
            "heading": f"Edit College: {instance.code}" if instance else "Add College / Institute",
            "back_url": "academics:college_list",
            "page_title": "College Form",
            "breadcrumb": "Academics / Colleges / Form",
        },
    )


# ---------- Departments ----------
@permission_required("academics.view")
def department_list_view(request):
    college_id = request.GET.get("college", "")
    qs = Department.objects.select_related("college").annotate(program_count=Count("programs"))
    if college_id.isdigit():
        qs = qs.filter(college_id=int(college_id))
    return render(
        request,
        "academics/department_list.html",
        {
            "departments": qs,
            "colleges": College.objects.all(),
            "selected_college": college_id,
            "can_manage": request.user.has_perm_code("academics.manage"),
            "page_title": "Departments",
            "breadcrumb": "Academics / Departments",
        },
    )


@permission_required("academics.manage")
def department_form_view(request, pk=None):
    instance = get_object_or_404(Department, pk=pk) if pk else None
    form = DepartmentForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_audit_event(
            action="academics.department_saved",
            request=request,
            entity_type="Department",
            entity_id=obj.pk,
            description=f"{'Updated' if instance else 'Created'} department {obj.code}.",
        )
        messages.success(request, f"Department '{obj.name}' saved.")
        return redirect("academics:department_list")
    return render(
        request,
        "academics/simple_form.html",
        {
            "form": form,
            "heading": f"Edit Department: {instance.code}" if instance else "Add Department",
            "back_url": "academics:department_list",
            "page_title": "Department Form",
            "breadcrumb": "Academics / Departments / Form",
        },
    )


# ---------- Programs ----------
@permission_required("academics.view")
def program_list_view(request):
    dept_id = request.GET.get("department", "")
    qs = Program.objects.select_related("department", "department__college")
    if dept_id.isdigit():
        qs = qs.filter(department_id=int(dept_id))
    return render(
        request,
        "academics/program_list.html",
        {
            "programs": qs,
            "departments": Department.objects.all(),
            "selected_dept": dept_id,
            "can_manage": request.user.has_perm_code("academics.manage"),
            "page_title": "Academic Programs",
            "breadcrumb": "Academics / Programs",
        },
    )


@permission_required("academics.manage")
def program_form_view(request, pk=None):
    instance = get_object_or_404(Program, pk=pk) if pk else None
    form = ProgramForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_audit_event(
            action="academics.program_saved",
            request=request,
            entity_type="Program",
            entity_id=obj.pk,
            description=f"{'Updated' if instance else 'Created'} program {obj.code}.",
        )
        messages.success(request, f"Program '{obj.name}' saved.")
        return redirect("academics:program_list")
    return render(
        request,
        "academics/simple_form.html",
        {
            "form": form,
            "heading": f"Edit Program: {instance.code}" if instance else "Add Academic Program",
            "back_url": "academics:program_list",
            "page_title": "Program Form",
            "breadcrumb": "Academics / Programs / Form",
        },
    )


# ---------- Academic Years & Semesters ----------
@permission_required("academics.view")
def calendar_view(request):
    years = AcademicYear.objects.prefetch_related("semesters").order_by("-start_date")
    return render(
        request,
        "academics/calendar.html",
        {
            "years": years,
            "can_manage": request.user.has_perm_code("academics.manage"),
            "page_title": "Academic Calendar",
            "breadcrumb": "Academics / Years & Semesters",
        },
    )


@permission_required("academics.manage")
def year_form_view(request, pk=None):
    instance = get_object_or_404(AcademicYear, pk=pk) if pk else None
    form = AcademicYearForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        if obj.is_current:
            set_current_academic_year(obj)
        log_audit_event(
            action="academics.year_saved",
            request=request,
            entity_type="AcademicYear",
            entity_id=obj.pk,
            description=f"Saved academic year '{obj.label}'.",
        )
        messages.success(request, f"Academic year '{obj.label}' saved.")
        return redirect("academics:calendar")
    return render(
        request,
        "academics/simple_form.html",
        {
            "form": form,
            "heading": f"Edit Academic Year: {instance.label}" if instance else "Add Academic Year",
            "back_url": "academics:calendar",
            "page_title": "Academic Year",
            "breadcrumb": "Academics / Calendar / Year",
        },
    )


@permission_required("academics.manage")
def semester_form_view(request, pk=None):
    instance = get_object_or_404(Semester, pk=pk) if pk else None
    form = SemesterForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        if obj.status == Semester.Status.ACTIVE:
            activate_semester(obj)
        log_audit_event(
            action="academics.semester_saved",
            request=request,
            entity_type="Semester",
            entity_id=obj.pk,
            description=f"Saved semester '{obj}'.",
        )
        messages.success(request, f"Semester '{obj}' saved.")
        return redirect("academics:calendar")
    return render(
        request,
        "academics/simple_form.html",
        {
            "form": form,
            "heading": f"Edit Semester: {instance.name}" if instance else "Add Semester",
            "back_url": "academics:calendar",
            "page_title": "Semester",
            "breadcrumb": "Academics / Calendar / Semester",
        },
    )


@require_POST
@permission_required("academics.manage")
def semester_activate_view(request, pk: int):
    sem = get_object_or_404(Semester.objects.select_related("academic_year"), pk=pk)
    activate_semester(sem)
    log_audit_event(
        action="academics.semester_activated",
        request=request,
        entity_type="Semester",
        entity_id=sem.pk,
        description=f"Activated semester '{sem}'.",
    )
    messages.success(request, f"'{sem}' is now the active semester.")
    return redirect("academics:calendar")


# ---------- Courses, Prerequisites & Curriculum ----------
@permission_required("academics.view")
def course_list_view(request):
    query = request.GET.get("q", "").strip()
    dept_id = request.GET.get("department", "").strip()
    course_type = request.GET.get("course_type", "").strip()

    qs = Course.objects.select_related("department").annotate(
        prereq_count=Count("prerequisite_links", distinct=True),
        offering_count=Count("offerings", distinct=True),
    ).order_by("course_code")
    if query:
        qs = qs.filter(Q(course_code__icontains=query) | Q(title__icontains=query))
    if dept_id.isdigit():
        qs = qs.filter(department_id=int(dept_id))
    if course_type:
        qs = qs.filter(course_type=course_type)

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "academics/course_list.html",
        {
            "page_obj": page_obj,
            "departments": Department.objects.all(),
            "course_types": Course.CourseType.choices,
            "query": query,
            "selected_dept": dept_id,
            "selected_type": course_type,
            "can_manage": request.user.has_perm_code("academics.manage"),
            "page_title": "Course Catalog",
            "breadcrumb": "Academics / Courses",
        },
    )


@permission_required("academics.manage")
def course_form_view(request, pk=None):
    instance = get_object_or_404(Course, pk=pk) if pk else None
    form = CourseForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_audit_event(
            action="academics.course_saved",
            request=request,
            entity_type="Course",
            entity_id=obj.pk,
            description=f"{'Updated' if instance else 'Created'} course {obj.course_code}.",
        )
        messages.success(request, f"Course '{obj.course_code}' saved.")
        return redirect("academics:course_detail", pk=obj.pk)
    return render(
        request,
        "academics/simple_form.html",
        {
            "form": form,
            "heading": f"Edit Course: {instance.course_code}" if instance else "Add Course",
            "back_url": "academics:course_list",
            "page_title": "Course Form",
            "breadcrumb": "Academics / Courses / Form",
        },
    )


@permission_required("academics.view")
def course_detail_view(request, pk: int):
    course = get_object_or_404(Course.objects.select_related("department"), pk=pk)
    prereqs = course.prerequisite_links.select_related("prerequisite_course")
    required_for = course.required_for_links.select_related("course")
    program_links = course.program_mappings.select_related("program")
    offerings = course.offerings.select_related("semester", "semester__academic_year")

    return render(
        request,
        "academics/course_detail.html",
        {
            "course": course,
            "prereqs": prereqs,
            "required_for": required_for,
            "program_links": program_links,
            "offerings": offerings,
            "prereq_form": CoursePrerequisiteForm(course=course),
            "program_form": ProgramCourseForm(),
            "can_manage": request.user.has_perm_code("academics.manage"),
            "page_title": f"{course.course_code} - {course.title}",
            "breadcrumb": f"Academics / Courses / {course.course_code}",
        },
    )


@require_POST
@permission_required("academics.manage")
def prerequisite_add_view(request, course_pk: int):
    course = get_object_or_404(Course, pk=course_pk)
    form = CoursePrerequisiteForm(course, request.POST)
    if form.is_valid():
        try:
            link = form.save(commit=False)
            link.course = course
            link.full_clean()
            link.save()
        except (ValidationError, IntegrityError) as exc:
            messages.error(request, str(exc))
        else:
            log_audit_event(
                action="academics.prerequisite_added",
                request=request,
                entity_type="CoursePrerequisite",
                entity_id=link.pk,
                description=f"{course.course_code} requires {link.prerequisite_course.course_code}.",
            )
            messages.success(request, "Prerequisite added.")
    else:
        for errs in form.errors.values():
            for e in errs:
                messages.error(request, e)
    return redirect("academics:course_detail", pk=course.pk)


@require_POST
@permission_required("academics.manage")
def prerequisite_remove_view(request, link_pk: int):
    link = get_object_or_404(CoursePrerequisite.objects.select_related("course", "prerequisite_course"), pk=link_pk)
    course_pk = link.course_id
    desc = f"Removed prerequisite {link.prerequisite_course.course_code} from {link.course.course_code}."
    link.delete()
    log_audit_event(action="academics.prerequisite_removed", request=request, description=desc)
    messages.info(request, "Prerequisite removed.")
    return redirect("academics:course_detail", pk=course_pk)


@require_POST
@permission_required("academics.manage")
def program_course_add_view(request, course_pk: int):
    course = get_object_or_404(Course, pk=course_pk)
    form = ProgramCourseForm(request.POST)
    if form.is_valid():
        try:
            mapping = form.save(commit=False)
            mapping.course = course
            mapping.save()
            messages.success(request, f"Mapped {course.course_code} to {mapping.program.code}.")
        except IntegrityError:
            messages.warning(request, "This course is already mapped to that program.")
    else:
        messages.error(request, "Please check curriculum mapping fields.")
    return redirect("academics:course_detail", pk=course.pk)


# ---------- Course Offerings ----------
@permission_required("academics.view")
def offering_list_view(request):
    semester_id = request.GET.get("semester", "").strip()
    dept_id = request.GET.get("department", "").strip()
    status = request.GET.get("status", "").strip()

    qs = CourseOffering.objects.select_related(
        "course", "course__department", "semester", "semester__academic_year"
    )
    if semester_id.isdigit():
        qs = qs.filter(semester_id=int(semester_id))
    if dept_id.isdigit():
        qs = qs.filter(course__department_id=int(dept_id))
    if status:
        qs = qs.filter(status=status)

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "academics/offering_list.html",
        {
            "page_obj": page_obj,
            "semesters": Semester.objects.select_related("academic_year"),
            "departments": Department.objects.all(),
            "statuses": CourseOffering.Status.choices,
            "selected_semester": semester_id,
            "selected_dept": dept_id,
            "selected_status": status,
            "can_manage": request.user.has_perm_code("academics.manage"),
            "page_title": "Course Offerings",
            "breadcrumb": "Academics / Offerings",
        },
    )


@permission_required("academics.manage")
def offering_form_view(request, pk=None):
    instance = get_object_or_404(CourseOffering, pk=pk) if pk else None
    form = CourseOfferingForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_audit_event(
            action="academics.offering_saved",
            request=request,
            entity_type="CourseOffering",
            entity_id=obj.pk,
            description=f"Saved offering {obj}.",
        )
        messages.success(request, f"Offering '{obj}' saved.")
        return redirect("academics:offering_list")
    return render(
        request,
        "academics/simple_form.html",
        {
            "form": form,
            "heading": f"Edit Offering: {instance}" if instance else "Schedule Course Offering",
            "back_url": "academics:offering_list",
            "page_title": "Course Offering Form",
            "breadcrumb": "Academics / Offerings / Form",
        },
    )
