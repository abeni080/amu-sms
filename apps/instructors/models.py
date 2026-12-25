"""Instructor profiles and teaching assignments per CourseOffering."""
from django.conf import settings
from django.db import models

from apps.academics.models import CourseOffering, Department
from apps.core.models import TimeStampedModel


class Instructor(TimeStampedModel):
    class EmploymentStatus(models.TextChoices):
        ACTIVE = "active", "Active"
        ON_LEAVE = "on_leave", "On Leave"
        INACTIVE = "inactive", "Inactive"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="instructor_profile",
    )
    employee_id = models.CharField(max_length=50, unique=True, db_index=True)
    department = models.ForeignKey(
        Department, on_delete=models.PROTECT, related_name="instructors"
    )
    academic_rank = models.CharField(max_length=80, blank=True, default="Lecturer")
    specialization = models.CharField(max_length=150, blank=True)
    office_location = models.CharField(max_length=100, blank=True)
    employment_status = models.CharField(
        max_length=20, choices=EmploymentStatus.choices, default=EmploymentStatus.ACTIVE
    )
    hire_date = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "instructors"
        ordering = ["employee_id"]

    def __str__(self) -> str:
        return f"{self.employee_id} - {self.user.full_display_name}"


class InstructorAssignment(TimeStampedModel):
    class AssignmentRole(models.TextChoices):
        LEAD = "lead", "Lead Instructor"
        CO_INSTRUCTOR = "co_instructor", "Co-Instructor"
        LAB_ASSISTANT = "lab_assistant", "Lab / Tutorial Assistant"

    instructor = models.ForeignKey(
        Instructor, on_delete=models.PROTECT, related_name="teaching_assignments"
    )
    course_offering = models.ForeignKey(
        CourseOffering, on_delete=models.PROTECT, related_name="instructor_assignments"
    )
    assignment_role = models.CharField(
        max_length=20, choices=AssignmentRole.choices, default=AssignmentRole.LEAD
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="instructor_assignments_made",
    )

    class Meta:
        db_table = "instructor_assignments"
        constraints = [
            models.UniqueConstraint(
                fields=["instructor", "course_offering"],
                name="uq_instructor_course_offering",
            )
        ]

    def __str__(self) -> str:
        return f"{self.instructor.employee_id} -> {self.course_offering}"
