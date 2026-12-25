"""Course registration model with duplicate prevention and approval tracking."""
from django.conf import settings
from django.db import models

from apps.academics.models import CourseOffering, Semester
from apps.core.models import TimeStampedModel
from apps.students.models import Student


class CourseRegistration(TimeStampedModel):
    """Student enrollment record in a specific semester CourseOffering."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending Approval"
        APPROVED = "approved", "Approved / Enrolled"
        REJECTED = "rejected", "Rejected"
        DROPPED = "dropped", "Dropped"
        COMPLETED = "completed", "Completed"

    student = models.ForeignKey(
        Student, on_delete=models.PROTECT, related_name="registrations"
    )
    course_offering = models.ForeignKey(
        CourseOffering, on_delete=models.PROTECT, related_name="registrations"
    )
    semester = models.ForeignKey(
        Semester, on_delete=models.PROTECT, related_name="registrations"
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    registered_at = models.DateTimeField(auto_now_add=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="approved_registrations",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    dropped_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    is_override = models.BooleanField(default=False)
    override_reason = models.TextField(blank=True)

    class Meta:
        db_table = "course_registrations"
        ordering = ["-registered_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "course_offering"],
                name="uq_student_course_offering",
            )
        ]
        indexes = [
            models.Index(fields=["student", "semester", "status"]),
            models.Index(fields=["semester", "status"]),
        ]

    @property
    def status_badge_class(self) -> str:
        mapping = {
            self.Status.PENDING: "warning",
            self.Status.APPROVED: "success",
            self.Status.REJECTED: "danger",
            self.Status.DROPPED: "secondary",
            self.Status.COMPLETED: "primary",
        }
        return mapping.get(self.status, "secondary")

    def __str__(self) -> str:
        return f"{self.student.student_id_number} -> {self.course_offering} [{self.status}]"
