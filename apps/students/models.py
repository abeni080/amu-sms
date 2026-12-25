"""Student profile and append-only academic status history models."""
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.academics.models import Department, Program, Semester
from apps.core.models import SoftDeleteModel


def student_photo_upload_path(instance, filename: str) -> str:
    """Generate a non-guessable UUID path for private student photographs."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
    if ext not in {"jpg", "jpeg", "png", "webp"}:
        ext = "jpg"
    return f"students/photos/{uuid.uuid4().hex}.{ext}"


class Student(SoftDeleteModel):
    """Core student record linked one-to-one with a User account."""

    class AcademicStatus(models.TextChoices):
        ACTIVE = "active", "Active"
        PROBATION = "probation", "Academic Probation"
        SUSPENDED = "suspended", "Suspended"
        WITHDRAWN = "withdrawn", "Withdrawn"
        DISMISSED = "dismissed", "Dismissed"
        GRADUATED = "graduated", "Graduated"

    class Gender(models.TextChoices):
        MALE = "male", "Male"
        FEMALE = "female", "Female"
        OTHER = "other", "Other / Prefer not to say"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="student_profile",
    )
    student_id_number = models.CharField(max_length=50, unique=True, db_index=True)
    department = models.ForeignKey(
        Department, on_delete=models.PROTECT, related_name="students"
    )
    program = models.ForeignKey(
        Program, on_delete=models.PROTECT, related_name="students"
    )
    admission_year = models.PositiveSmallIntegerField(db_index=True)
    entry_semester = models.ForeignKey(
        Semester,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="admitted_students",
    )
    current_year_level = models.PositiveSmallIntegerField(default=1)
    academic_status = models.CharField(
        max_length=20,
        choices=AcademicStatus.choices,
        default=AcademicStatus.ACTIVE,
        db_index=True,
    )

    # Personal & Contact Information
    gender = models.CharField(max_length=15, choices=Gender.choices, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    nationality = models.CharField(max_length=80, default="Ethiopian", blank=True)
    region = models.CharField(max_length=100, blank=True)
    address = models.CharField(max_length=255, blank=True)

    # Emergency Contact
    emergency_contact_name = models.CharField(max_length=150, blank=True)
    emergency_contact_phone = models.CharField(max_length=30, blank=True)
    emergency_contact_relation = models.CharField(max_length=60, blank=True)

    # Private Photograph (served exclusively via authorized view)
    photo = models.ImageField(
        upload_to=student_photo_upload_path, null=True, blank=True
    )

    class Meta:
        db_table = "students"
        ordering = ["student_id_number"]
        indexes = [
            models.Index(fields=["department", "academic_status"]),
            models.Index(fields=["program", "current_year_level"]),
        ]

    @property
    def status_badge_class(self) -> str:
        mapping = {
            self.AcademicStatus.ACTIVE: "success",
            self.AcademicStatus.PROBATION: "warning",
            self.AcademicStatus.SUSPENDED: "danger",
            self.AcademicStatus.WITHDRAWN: "secondary",
            self.AcademicStatus.DISMISSED: "dark",
            self.AcademicStatus.GRADUATED: "info",
        }
        return mapping.get(self.academic_status, "secondary")

    def clean(self):
        super().clean()
        if self.program_id and self.department_id:
            if self.program.department_id != self.department_id:
                raise ValidationError(
                    {"program": "Selected program does not belong to the chosen department."}
                )

    def __str__(self) -> str:
        return f"{self.student_id_number} - {self.user.full_display_name}"


class StudentStatusHistory(models.Model):
    """Append-only academic standing/status change audit trail."""

    student = models.ForeignKey(
        Student, on_delete=models.PROTECT, related_name="status_history"
    )
    previous_status = models.CharField(
        max_length=20, choices=Student.AcademicStatus.choices, blank=True
    )
    new_status = models.CharField(
        max_length=20, choices=Student.AcademicStatus.choices
    )
    semester = models.ForeignKey(
        Semester, null=True, blank=True, on_delete=models.SET_NULL
    )
    reason = models.TextField()
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="student_status_changes",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "student_status_history"
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError("Student status history is append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Student status history cannot be deleted.")

    def __str__(self) -> str:
        return f"{self.student.student_id_number}: {self.previous_status} -> {self.new_status}"
