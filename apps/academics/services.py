"""Academic structure domain services (prerequisite cycle check, active calendar)."""
from collections import deque

from django.db import transaction

from apps.core.models import AcademicSetting

from .models import AcademicYear, CoursePrerequisite, Semester


def would_create_prerequisite_cycle(course_id: int, prerequisite_course_id: int) -> bool:
    """Return True if adding (course_id -> prerequisite_course_id) creates a cycle.

    BFS starting from prerequisite_course_id following existing prerequisite edges:
    if we can reach course_id, adding course_id -> prerequisite_course_id closes a loop.
    """
    if course_id == prerequisite_course_id:
        return True

    adjacency: dict[int, list[int]] = {}
    for c_id, p_id in CoursePrerequisite.objects.values_list("course_id", "prerequisite_course_id"):
        adjacency.setdefault(c_id, []).append(p_id)

    visited = set()
    queue = deque([prerequisite_course_id])
    while queue:
        current = queue.popleft()
        if current == course_id:
            return True
        if current in visited:
            continue
        visited.add(current)
        for nxt in adjacency.get(current, []):
            if nxt not in visited:
                queue.append(nxt)
    return False


@transaction.atomic
def set_current_academic_year(year: AcademicYear) -> None:
    AcademicYear.objects.exclude(pk=year.pk).update(is_current=False)
    year.is_current = True
    year.save(update_fields=["is_current", "updated_at"])


@transaction.atomic
def activate_semester(semester: Semester) -> None:
    """Mark selected semester as ACTIVE and sync topbar academic period setting."""
    Semester.objects.filter(status=Semester.Status.ACTIVE).exclude(pk=semester.pk).update(
        status=Semester.Status.CLOSED
    )
    semester.status = Semester.Status.ACTIVE
    semester.save(update_fields=["status", "updated_at"])

    set_current_academic_year(semester.academic_year)

    label = f"{semester.academic_year.label} - {semester.name}"
    AcademicSetting.objects.update_or_create(
        setting_key="active_academic_period_label",
        defaults={
            "setting_value": label,
            "value_type": AcademicSetting.ValueType.STRING,
            "category": "academics",
            "description": "Current active academic period displayed across the portal.",
            "is_demo_default": False,
        },
    )
