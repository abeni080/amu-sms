"""Configurable grading scales, assessments, scores, grades, history, and GPA/CGPA summaries."""
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from apps.academics.models import CourseOffering, Semester
from apps.core.models import TimeStampedModel
from apps.registration.models import CourseRegistration
from apps.students.models import Student


class GradingScale(TimeStampedModel):
    """Versioned configurable university grading scale."""

    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)
    max_gpa_point = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal("4.00"))
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_demo_default = models.BooleanField(
        default=True,
        help_text="True until confirmed against official AMU Senate Legislation.",
    )

    class Meta:
        db_table = "grading_scales"
        ordering = ["-is_default", "name"]

    def __str__(self) -> str:
        return self.name


class GradingScaleEntry(models.Model):
    """Score-range to letter-grade & grade-point mapping row."""

    grading_scale = models.ForeignKey(
        GradingScale, on_delete=models.CASCADE, related_name="entries"
    )
    letter_grade = models.CharField(max_length=10)
    min_score = models.DecimalField(max_digits=5, decimal_places=2)
    max_score = models.DecimalField(max_digits=5, decimal_places=2)
    grade_point = models.DecimalField(max_digits=4, decimal_places=2)
    is_passing = models.BooleanField(default=True)
    counts_in_gpa = models.BooleanField(default=True)
    description = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = "grading_scale_entries"
        ordering = ["-min_score"]
        constraints = [
            models.UniqueConstraint(
                fields=["grading_scale", "letter_grade"],
                name="uq_scale_letter_grade",
            ),
            models.CheckConstraint(
                condition=Q(min_score__lte=F("max_score")),
                name="chk_scale_entry_range",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.letter_grade} ({self.min_score}-{self.max_score} = {self.grade_point})"


class Assessment(TimeStampedModel):
    """Weighted assessment item belonging to a CourseOffering (sum of weights = 100%)."""

    class Category(models.TextChoices):
        ASSIGNMENT = "assignment", "Assignment"
        QUIZ = "quiz", "Quiz"
        MIDTERM = "midterm", "Midterm Exam"
        FINAL = "final", "Final Exam"
        LAB = "lab", "Lab / Practical"
        PROJECT = "project", "Project"

    course_offering = models.ForeignKey(
        CourseOffering, on_delete=models.CASCADE, related_name="assessments"
    )
    title = models.CharField(max_length=120)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.ASSIGNMENT)
    max_score = models.DecimalField(max_digits=6, decimal_places=2)
    weight_percent = models.DecimalField(max_digits=5, decimal_places=2)
    due_date = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_assessments",
    )

    class Meta:
        db_table = "assessments"
        ordering = ["course_offering", "category", "title"]
        constraints = [
            models.CheckConstraint(condition=Q(max_score__gt=0), name="chk_assessment_max_score_pos"),
            models.CheckConstraint(condition=Q(weight_percent__gt=0), name="chk_assessment_weight_pos"),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.weight_percent}% / max {self.max_score})"


class AssessmentScore(TimeStampedModel):
    """Raw mark earned by a registered student on a specific Assessment."""

    assessment = models.ForeignKey(
        Assessment, on_delete=models.CASCADE, related_name="scores"
    )
    registration = models.ForeignKey(
        CourseRegistration, on_delete=models.PROTECT, related_name="assessment_scores"
    )
    score = models.DecimalField(max_digits=6, decimal_places=2)
    remarks = models.CharField(max_length=255, blank=True)
    entered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="scores_entered",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="scores_updated",
    )

    class Meta:
        db_table = "assessment_scores"
        constraints = [
            models.UniqueConstraint(
                fields=["assessment", "registration"], name="uq_assessment_registration_score"
            ),
            models.CheckConstraint(condition=Q(score__gte=0), name="chk_score_non_negative"),
        ]

    def clean(self):
        super().clean()
        if self.assessment_id and self.score is not None:
            if self.score > self.assessment.max_score:
                raise ValidationError(
                    f"Score ({self.score}) cannot exceed assessment max score ({self.assessment.max_score})."
                )

    def __str__(self) -> str:
        return f"{self.registration.student.student_id_number} - {self.assessment.title}: {self.score}"


class Grade(TimeStampedModel):
    """Computed final course grade pinned to the GradingScale used at evaluation time."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted for Review"
        APPROVED = "approved", "Approved"
        PUBLISHED = "published", "Published"
        LOCKED = "locked", "Locked"

    class SpecialMark(models.TextChoices):
        NONE = "", "Standard Grade"
        INCOMPLETE = "I", "Incomplete (I)"
        NO_GRADE = "NG", "No Grade (NG)"
        WITHDRAWN = "W", "Withdrawn (W)"

    registration = models.OneToOneField(
        CourseRegistration, on_delete=models.PROTECT, related_name="grade"
    )
    grading_scale = models.ForeignKey(
        GradingScale, on_delete=models.PROTECT, related_name="grades"
    )
    total_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    letter_grade = models.CharField(max_length=10, blank=True)
    grade_point = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    special_mark = models.CharField(
        max_length=5, choices=SpecialMark.choices, default=SpecialMark.NONE, blank=True
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="grades_approved",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="grades_published",
    )
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "grades"
        ordering = ["registration__student__student_id_number"]

    @property
    def status_badge_class(self) -> str:
        mapping = {
            self.Status.DRAFT: "secondary",
            self.Status.SUBMITTED: "warning",
            self.Status.APPROVED: "info",
            self.Status.PUBLISHED: "success",
            self.Status.LOCKED: "dark",
        }
        return mapping.get(self.status, "secondary")

    def __str__(self) -> str:
        return f"{self.registration.student.student_id_number} - {self.registration.course_offering.course.course_code}: {self.letter_grade or self.special_mark}"


class GradeModificationHistory(models.Model):
    """Immutable append-only audit trail for every assessment score or final grade change."""

    entity_type = models.CharField(max_length=40)  # AssessmentScore / Grade
    entity_id = models.PositiveBigIntegerField()
    registration = models.ForeignKey(
        CourseRegistration, on_delete=models.PROTECT, related_name="grade_history"
    )
    previous_value = models.JSONField(null=True, blank=True)
    new_value = models.JSONField(null=True, blank=True)
    reason = models.TextField()
    modified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="grade_modifications",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "grade_modification_history"
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError("Grade modification history is append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Grade modification history cannot be deleted.")

    def __str__(self) -> str:
        return f"{self.entity_type}#{self.entity_id} ({self.created_at:%Y-%m-%d})"


class StudentSemesterSummary(models.Model):
    """Cached GPA & CGPA summary recalculated transactionally on grade publish/revision."""

    student = models.ForeignKey(
        Student, on_delete=models.PROTECT, related_name="semester_summaries"
    )
    semester = models.ForeignKey(
        Semester, on_delete=models.PROTECT, related_name="student_summaries"
    )
    grading_scale = models.ForeignKey(
        GradingScale, null=True, blank=True, on_delete=models.SET_NULL
    )
    semester_credits_attempted = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0.00"))
    semester_credits_earned = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0.00"))
    semester_grade_points = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    semester_gpa = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal("0.00"))
    cumulative_credits_attempted = models.DecimalField(max_digits=7, decimal_places=2, default=Decimal("0.00"))
    cumulative_credits_earned = models.DecimalField(max_digits=7, decimal_places=2, default=Decimal("0.00"))
    cumulative_grade_points = models.DecimalField(max_digits=9, decimal_places=2, default=Decimal("0.00"))
    cgpa = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal("0.00"))
    standing_status = models.CharField(max_length=50, default="Good Standing")
    computed_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "student_semester_summaries"
        ordering = ["semester__start_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "semester"], name="uq_student_semester_summary"
            )
        ]

    def __str__(self) -> str:
        return f"{self.student.student_id_number} - {self.semester.name} (GPA {self.semester_gpa} / CGPA {self.cgpa})"
