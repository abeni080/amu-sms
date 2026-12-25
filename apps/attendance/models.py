"""Attendance session and per-student record models."""
from django.conf import settings
from django.db import models

from apps.academics.models import CourseOffering
from apps.core.models import TimeStampedModel
from apps.registration.models import CourseRegistration


class AttendanceSession(TimeStampedModel):
    class SessionType(models.TextChoices):
        LECTURE = "lecture", "Lecture"
        LAB = "lab", "Laboratory"
        TUTORIAL = "tutorial", "Tutorial"

    course_offering = models.ForeignKey(
        CourseOffering, on_delete=models.CASCADE, related_name="attendance_sessions"
    )
    session_date = models.DateField(db_index=True)
    topic = models.CharField(max_length=180, blank=True)
    session_type = models.CharField(
        max_length=20, choices=SessionType.choices, default=SessionType.LECTURE
    )
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="recorded_attendance_sessions",
    )

    class Meta:
        db_table = "attendance_sessions"
        ordering = ["-session_date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.course_offering.course.course_code} [{self.session_date}] ({self.get_session_type_display()})"


class AttendanceRecord(TimeStampedModel):
    class Status(models.TextChoices):
        PRESENT = "present", "Present"
        ABSENT = "absent", "Absent"
        LATE = "late", "Late"
        EXCUSED = "excused", "Excused"

    attendance_session = models.ForeignKey(
        AttendanceSession, on_delete=models.CASCADE, related_name="records"
    )
    registration = models.ForeignKey(
        CourseRegistration, on_delete=models.PROTECT, related_name="attendance_records"
    )
    status = models.CharField(
        max_length=15, choices=Status.choices, default=Status.PRESENT, db_index=True
    )
    remarks = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = "attendance_records"
        constraints = [
            models.UniqueConstraint(
                fields=["attendance_session", "registration"],
                name="uq_attendance_session_registration",
            )
        ]

    @property
    def badge_class(self) -> str:
        mapping = {
            self.Status.PRESENT: "success",
            self.Status.LATE: "warning",
            self.Status.EXCUSED: "info",
            self.Status.ABSENT: "danger",
        }
        return mapping.get(self.status, "secondary")

    def __str__(self) -> str:
        return f"{self.registration.student.student_id_number} - {self.attendance_session.session_date}: {self.status}"
