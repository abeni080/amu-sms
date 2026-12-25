"""Instructor creation, atomic employee ID generation, and offering assignment services."""
import secrets

from django.db import transaction

from apps.accounts.models import Role, User, UserRole
from apps.accounts.services import log_audit_event
from apps.core.services import next_sequence_value

from .models import Instructor, InstructorAssignment


def generate_employee_id(department_code: str) -> str:
    dept = department_code.upper().replace(" ", "")
    seq = next_sequence_value(f"instructor_{dept}")
    return f"AMU-EMP/{dept}/{seq:03d}"


@transaction.atomic
def create_instructor_with_account(
    *, request, user_data: dict, instructor_data: dict
) -> tuple[Instructor, str]:
    temp_password = f"Inst-{secrets.token_urlsafe(8)}!"
    role, _ = Role.objects.get_or_create(
        code="instructor",
        defaults={"name": "Instructor / Lecturer", "is_system_role": True},
    )
    user = User(
        username=user_data["username"].strip(),
        email=user_data["email"].strip(),
        first_name=user_data["first_name"].strip(),
        middle_name=user_data.get("middle_name", "").strip(),
        last_name=user_data["last_name"].strip(),
        phone=user_data.get("phone", "").strip(),
        must_change_password=True,
        is_active=True,
    )
    user.set_password(temp_password)
    user.save()
    UserRole.objects.create(
        user=user,
        role=role,
        scope_type=UserRole.ScopeType.GLOBAL,
        assigned_by=request.user if request and request.user.is_authenticated else None,
    )

    dept = instructor_data["department"]
    instructor = Instructor.objects.create(
        user=user,
        employee_id=generate_employee_id(dept.code),
        department=dept,
        academic_rank=instructor_data.get("academic_rank", "Lecturer"),
        specialization=instructor_data.get("specialization", ""),
        office_location=instructor_data.get("office_location", ""),
        hire_date=instructor_data.get("hire_date"),
    )
    log_audit_event(
        action="instructors.created",
        request=request,
        entity_type="Instructor",
        entity_id=instructor.pk,
        description=f"Registered instructor {instructor.employee_id}.",
    )
    return instructor, temp_password


def is_user_assigned_to_offering(user: User, offering_id: int) -> bool:
    return InstructorAssignment.objects.filter(
        instructor__user=user, course_offering_id=offering_id
    ).exists()
