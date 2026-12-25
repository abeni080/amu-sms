"""Scoped announcements and targeted in-app notifications."""
from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class Announcement(TimeStampedModel):
    class TargetScope(models.TextChoices):
        ALL = "all", "All University Users"
        ROLE = "role", "Specific Role"
        COLLEGE = "college", "Specific College"
        DEPARTMENT = "department", "Specific Department"
        PROGRAM = "program", "Specific Program"
        COURSE_OFFERING = "course_offering", "Specific Course Offering"

    class Priority(models.TextChoices):
        NORMAL = "normal", "Normal"
        IMPORTANT = "important", "Important"
        URGENT = "urgent", "Urgent"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"

    title = models.CharField(max_length=180)
    content = models.TextField()
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="authored_announcements",
    )
    target_scope = models.CharField(
        max_length=20, choices=TargetScope.choices, default=TargetScope.ALL, db_index=True
    )
    target_value = models.CharField(
        max_length=60,
        blank=True,
        help_text="Role code (e.g. student) or ID for college/department/program/offering.",
    )
    priority = models.CharField(
        max_length=15, choices=Priority.choices, default=Priority.NORMAL
    )
    is_pinned = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=15, choices=Status.choices, default=Status.PUBLISHED, db_index=True
    )

    class Meta:
        db_table = "announcements"
        ordering = ["-is_pinned", "-published_at", "-created_at"]

    @property
    def badge_class(self) -> str:
        return {"urgent": "danger", "important": "warning", "normal": "primary"}.get(
            self.priority, "primary"
        )

    def __str__(self) -> str:
        return self.title


class Notification(models.Model):
    class Category(models.TextChoices):
        GENERAL = "general", "General"
        REGISTRATION = "registration", "Registration"
        GRADE = "grade", "Grades & Results"
        ANNOUNCEMENT = "announcement", "Announcement"
        DEADLINE = "deadline", "Deadline"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    title = models.CharField(max_length=180)
    message = models.TextField()
    category = models.CharField(
        max_length=20, choices=Category.choices, default=Category.GENERAL
    )
    reference_type = models.CharField(max_length=50, blank=True)
    reference_id = models.CharField(max_length=50, blank=True)
    link_url = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "is_read", "created_at"])]

    def __str__(self) -> str:
        return f"Notify({self.user.username}): {self.title}"
