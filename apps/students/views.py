"""Student directory, registration, profile, edit, status change, archive, and private photo views."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.academics.models import Department, Program
from apps.accounts.decorators import permission_required
from apps.accounts.services import log_audit_event

from .forms import StudentEditForm, StudentRegistrationForm, StudentStatusChangeForm
from .models import Student
from .services import (
    change_student_status,
    create_student_with_account,
    student_photo_access_allowed,
    validate_and_sanitize_photo,
)

SORT_FIELDS = {
    "id": "student_id_number",
    "-id": "-student_id_number",
    "name": "user__first_name",
    "-name": "-user__first_name",
    "year": "current_year_level",
    "-year": "-current_year_level",
    "status": "academic_status",
    "recent": "-created_at",
}


@login_required
def student_list_view(request):
    if not (
        request.user.has_perm_code("students.view")
        or request.user.has_perm_code("students.manage")
    ):
        raise PermissionDenied("You do not have permission to browse student records.")

    query = request.GET.get("q", "").strip()
    dept_id = request.GET.get("department", "").strip()
    program_id = request.GET.get("program", "").strip()
    status = request.GET.get("status", "").strip()
    year_level = request.GET.get("year_level", "").strip()
    sort_key = request.GET.get("sort", "id").strip()
    show_archived = request.GET.get("archived") == "1" and request.user.has_perm_code("students.manage")

    qs = Student.objects.select_related("user", "department", "program")
    qs = qs.deleted() if show_archived else qs.active()

    if query:
        qs = qs.filter(
            Q(student_id_number__icontains=query)
            | Q(user__first_name__icontains=query)
            | Q(user__middle_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(user__email__icontains=query)
            | Q(user__username__icontains=query)
        )
    if dept_id.isdigit():
        qs = qs.filter(department_id=int(dept_id))
    if program_id.isdigit():
        qs = qs.filter(program_id=int(program_id))
    if status:
        qs = qs.filter(academic_status=status)
    if year_level.isdigit():
        qs = qs.filter(current_year_level=int(year_level))

    qs = qs.order_by(SORT_FIELDS.get(sort_key, "student_id_number"))

    paginator = Paginator(qs, 15)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "students/student_list.html",
        {
            "page_obj": page_obj,
            "departments": Department.objects.filter(is_active=True),
            "programs": Program.objects.filter(is_active=True),
            "statuses": Student.AcademicStatus.choices,
            "query": query,
            "selected_dept": dept_id,
            "selected_program": program_id,
            "selected_status": status,
            "selected_year": year_level,
            "selected_sort": sort_key,
            "show_archived": show_archived,
            "page_title": "Students",
            "breadcrumb": "Student Management / Directory",
        },
    )


@permission_required("students.manage")
def student_register_view(request):
    form = StudentRegistrationForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        cd = form.cleaned_data
        try:
            student, temp_password = create_student_with_account(
                request=request,
                user_data={
                    "username": cd["username"],
                    "email": cd["email"],
                    "first_name": cd["first_name"],
                    "middle_name": cd.get("middle_name", ""),
                    "last_name": cd["last_name"],
                    "phone": cd.get("phone", ""),
                },
                student_data={
                    "department": cd["department"],
                    "program": cd["program"],
                    "admission_year": cd["admission_year"],
                    "entry_semester": cd.get("entry_semester"),
                    "current_year_level": cd["current_year_level"],
                    "gender": cd.get("gender", ""),
                    "date_of_birth": cd.get("date_of_birth"),
                    "nationality": cd.get("nationality", "Ethiopian"),
                    "region": cd.get("region", ""),
                    "address": cd.get("address", ""),
                    "emergency_contact_name": cd.get("emergency_contact_name", ""),
                    "emergency_contact_phone": cd.get("emergency_contact_phone", ""),
                    "emergency_contact_relation": cd.get("emergency_contact_relation", ""),
                },
                photo_file=cd.get("photo"),
            )
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            # Store one-time initial credentials in session to display once after redirect
            request.session["new_student_credentials"] = {
                "student_id": student.student_id_number,
                "username": student.user.username,
                "temp_password": temp_password,
            }
            messages.success(
                request, f"Student {student.student_id_number} registered successfully."
            )
            return redirect("students:detail", student_id=student.pk)

    return render(
        request,
        "students/student_form.html",
        {
            "form": form,
            "mode": "create",
            "page_title": "Register New Student",
            "breadcrumb": "Student Management / Register",
        },
    )


@login_required
def student_detail_view(request, student_id: int):
    student = get_object_or_404(
        Student.objects.select_related(
            "user", "department", "department__college", "program", "entry_semester"
        ),
        pk=student_id,
    )
    can_view_all = request.user.has_perm_code("students.view") or request.user.has_perm_code("students.manage")
    if not can_view_all and student.user_id != request.user.pk:
        raise PermissionDenied("You may only view your own student profile.")

    one_time_creds = None
    stored = request.session.get("new_student_credentials")
    if stored and stored.get("student_id") == student.student_id_number:
        one_time_creds = request.session.pop("new_student_credentials")

    status_form = StudentStatusChangeForm(initial={"new_status": student.academic_status})
    status_history = student.status_history.select_related("changed_by", "semester")

    return render(
        request,
        "students/student_detail.html",
        {
            "student": student,
            "status_form": status_form,
            "status_history": status_history,
            "one_time_creds": one_time_creds,
            "can_manage": request.user.has_perm_code("students.manage"),
            "page_title": student.user.full_display_name,
            "breadcrumb": f"Student Management / {student.student_id_number}",
        },
    )


@permission_required("students.manage")
def student_edit_view(request, student_id: int):
    student = get_object_or_404(Student.objects.select_related("user"), pk=student_id)
    form = StudentEditForm(request.POST or None, request.FILES or None, instance=student)

    if request.method == "POST" and form.is_valid():
        cd = form.cleaned_data
        try:
            with transaction.atomic():
                old_snapshot = {
                    "department": student.department.code,
                    "program": student.program.code,
                    "year_level": student.current_year_level,
                    "email": student.user.email,
                }
                updated = form.save(commit=False)
                photo_upload = cd.get("photo_upload")
                if photo_upload:
                    updated.photo = validate_and_sanitize_photo(photo_upload)
                updated.full_clean()
                updated.save()

                u = updated.user
                u.first_name = cd["first_name"].strip()
                u.middle_name = cd.get("middle_name", "").strip()
                u.last_name = cd["last_name"].strip()
                u.email = cd["email"].strip()
                u.phone = cd.get("phone", "").strip()
                u.save(update_fields=["first_name", "middle_name", "last_name", "email", "phone", "updated_at"])

            log_audit_event(
                action="students.updated",
                user=request.user,
                request=request,
                entity_type="Student",
                entity_id=updated.pk,
                description=f"Updated record for {updated.student_id_number}.",
                old_values=old_snapshot,
                new_values={
                    "department": updated.department.code,
                    "program": updated.program.code,
                    "year_level": updated.current_year_level,
                    "email": u.email,
                },
            )
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, f"Updated record for {updated.student_id_number}.")
            return redirect("students:detail", student_id=updated.pk)

    return render(
        request,
        "students/student_form.html",
        {
            "form": form,
            "student": student,
            "mode": "edit",
            "page_title": f"Edit {student.student_id_number}",
            "breadcrumb": f"Student Management / {student.student_id_number} / Edit",
        },
    )


@require_POST
@permission_required("students.manage")
def student_status_change_view(request, student_id: int):
    student = get_object_or_404(Student, pk=student_id)
    form = StudentStatusChangeForm(request.POST)
    if form.is_valid():
        change_student_status(
            request=request,
            student=student,
            new_status=form.cleaned_data["new_status"],
            reason=form.cleaned_data["reason"],
            semester=form.cleaned_data.get("semester"),
        )
        messages.success(request, f"Academic status updated for {student.student_id_number}.")
    else:
        messages.error(request, "Please provide a valid status and reason.")
    return redirect("students:detail", student_id=student.pk)


@require_POST
@permission_required("students.manage")
def student_archive_view(request, student_id: int):
    student = get_object_or_404(Student, pk=student_id)
    student.soft_delete()
    log_audit_event(
        action="students.archived",
        user=request.user,
        request=request,
        entity_type="Student",
        entity_id=student.pk,
        description=f"Soft-deleted (archived) student {student.student_id_number}.",
    )
    messages.info(request, f"Student {student.student_id_number} archived.")
    return redirect("students:list")


@require_POST
@permission_required("students.manage")
def student_restore_view(request, student_id: int):
    student = get_object_or_404(Student, pk=student_id)
    student.restore()
    log_audit_event(
        action="students.restored",
        user=request.user,
        request=request,
        entity_type="Student",
        entity_id=student.pk,
        description=f"Restored archived student {student.student_id_number}.",
    )
    messages.success(request, f"Student {student.student_id_number} restored.")
    return redirect("students:detail", student_id=student.pk)


@login_required
def student_photo_view(request, student_id: int):
    """Serve private student photograph only after object-level authorization."""
    student = get_object_or_404(Student, pk=student_id)
    if not student_photo_access_allowed(request.user, student):
        raise PermissionDenied("You are not authorized to view this photograph.")
    if not student.photo:
        raise Http404("No photograph uploaded.")

    response = FileResponse(student.photo.open("rb"))
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, max-age=300"
    return response


@login_required
def ajax_programs_by_department(request):
    """Return active programs for the selected department (AJAX helper)."""
    dept_id = request.GET.get("department_id", "")
    if not dept_id.isdigit():
        return JsonResponse({"programs": []})
    programs = list(
        Program.objects.filter(department_id=int(dept_id), is_active=True)
        .order_by("name")
        .values("id", "name", "degree_level", "admission_type")
    )
    return JsonResponse({"programs": programs})
