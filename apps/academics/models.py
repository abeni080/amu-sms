"""Academic structure, courses, curriculum, prerequisites, and semester offerings."""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from apps.core.models import TimeStampedModel


class College(TimeStampedModel):
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=150, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "colleges"
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class Department(TimeStampedModel):
    college = models.ForeignKey(
        College, on_delete=models.RESTRICT, related_name="departments"
    )
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "departments"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["college", "name"], name="uq_college_department_name"
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class Program(TimeStampedModel):
    class DegreeLevel(models.TextChoices):
        BSC = "BSc", "Bachelor of Science (BSc)"
        BA = "BA", "Bachelor of Arts (BA)"
        MSC = "MSc", "Master of Science (MSc)"
        MA = "MA", "Master of Arts (MA)"
        PHD = "PhD", "Doctor of Philosophy (PhD)"
        DIPLOMA = "Diploma", "Diploma"

    class AdmissionType(models.TextChoices):
        REGULAR = "regular", "Regular"
        EXTENSION = "extension", "Extension / Weekend"
        SUMMER = "summer", "Summer"
        DISTANCE = "distance", "Distance"

    department = models.ForeignKey(
        Department, on_delete=models.RESTRICT, related_name="programs"
    )
    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=150)
    degree_level = models.CharField(
        max_length=20, choices=DegreeLevel.choices, default=DegreeLevel.BSC
    )
    admission_type = models.CharField(
        max_length=20, choices=AdmissionType.choices, default=AdmissionType.REGULAR
    )
    duration_years = models.PositiveSmallIntegerField(default=4)
    total_credits_required = models.PositiveSmallIntegerField(default=120)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "programs"
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.degree_level} - {self.get_admission_type_display()})"


class AcademicYear(TimeStampedModel):
    label = models.CharField(max_length=30, unique=True)
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=False)

    class Meta:
        db_table = "academic_years"
        ordering = ["-start_date"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__gt=F("start_date")),
                name="chk_academic_year_dates",
            )
        ]

    def __str__(self) -> str:
        return self.label


class Semester(TimeStampedModel):
    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        ACTIVE = "active", "Active"
        CLOSED = "closed", "Closed"

    academic_year = models.ForeignKey(
        AcademicYear, on_delete=models.RESTRICT, related_name="semesters"
    )
    term_number = models.PositiveSmallIntegerField()
    name = models.CharField(max_length=80)
    start_date = models.DateField()
    end_date = models.DateField()
    reg_open_at = models.DateTimeField(null=True, blank=True)
    reg_close_at = models.DateTimeField(null=True, blank=True)
    add_drop_close_at = models.DateTimeField(null=True, blank=True)
    grade_submit_close_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PLANNED
    )

    class Meta:
        db_table = "semesters"
        ordering = ["-academic_year__start_date", "term_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["academic_year", "term_number"],
                name="uq_academic_year_term",
            ),
            models.CheckConstraint(
                condition=Q(end_date__gt=F("start_date")),
                name="chk_semester_dates",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.academic_year.label} - {self.name}"


class Course(TimeStampedModel):
    """Timeless course catalog definition (offered per semester via CourseOffering)."""

    class CourseType(models.TextChoices):
        CORE = "core", "Core / Major"
        ELECTIVE = "elective", "Elective"
        COMMON = "common", "Common / General"
        CAPSTONE = "capstone", "Project / Thesis"
        INTERNSHIP = "internship", "Internship / Fieldwork"

    department = models.ForeignKey(
        Department, on_delete=models.RESTRICT, related_name="courses"
    )
    course_code = models.CharField(max_length=25, unique=True, db_index=True)
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    credit_hours = models.DecimalField(max_digits=4, decimal_places=1)
    lecture_hours = models.PositiveSmallIntegerField(default=3)
    lab_hours = models.PositiveSmallIntegerField(default=0)
    tutorial_hours = models.PositiveSmallIntegerField(default=0)
    course_type = models.CharField(
        max_length=20, choices=CourseType.choices, default=CourseType.CORE
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "courses"
        ordering = ["course_code"]
        constraints = [
            models.CheckConstraint(
                condition=Q(credit_hours__gt=Decimal("0")),
                name="chk_course_credit_hours_positive",
            )
        ]

    def clean(self):
        super().clean()
        if self.course_code:
            self.course_code = self.course_code.strip().upper()

    def save(self, *args, **kwargs):
        if self.course_code:
            self.course_code = self.course_code.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.course_code} - {self.title} ({self.credit_hours} Cr)"


class ProgramCourse(TimeStampedModel):
    """Curriculum roadmap linking a Course to a Program at a target year/semester."""

    program = models.ForeignKey(
        Program, on_delete=models.CASCADE, related_name="curriculum_courses"
    )
    course = models.ForeignKey(
        Course, on_delete=models.RESTRICT, related_name="program_mappings"
    )
    year_level = models.PositiveSmallIntegerField(default=1)
    semester_number = models.PositiveSmallIntegerField(default=1)
    is_elective = models.BooleanField(default=False)

    class Meta:
        db_table = "program_courses"
        ordering = ["program", "year_level", "semester_number", "course__course_code"]
        constraints = [
            models.UniqueConstraint(
                fields=["program", "course"], name="uq_program_course"
            )
        ]

    def __str__(self) -> str:
        return f"{self.program.code}: {self.course.course_code} (Y{self.year_level}S{self.semester_number})"


class CoursePrerequisite(TimeStampedModel):
    """Directed prerequisite/corequisite edge with self-loop and cycle prevention."""

    class RelationType(models.TextChoices):
        PREREQUISITE = "prerequisite", "Prerequisite (must pass before)"
        COREQUISITE = "corequisite", "Corequisite (must take before or together)"

    course = models.ForeignKey(
        Course, on_delete=models.CASCADE, related_name="prerequisite_links"
    )
    prerequisite_course = models.ForeignKey(
        Course, on_delete=models.RESTRICT, related_name="required_for_links"
    )
    relation_type = models.CharField(
        max_length=20, choices=RelationType.choices, default=RelationType.PREREQUISITE
    )
    min_grade_point = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Minimum passing grade point required (configurable).",
    )

    class Meta:
        db_table = "course_prerequisites"
        constraints = [
            models.UniqueConstraint(
                fields=["course", "prerequisite_course"],
                name="uq_course_prerequisite",
            ),
            models.CheckConstraint(
                condition=~Q(course=F("prerequisite_course")),
                name="chk_no_self_prerequisite",
            ),
        ]

    def clean(self):
        super().clean()
        if self.course_id and self.prerequisite_course_id:
            if self.course_id == self.prerequisite_course_id:
                raise ValidationError("A course cannot be a prerequisite of itself.")
            from .services import would_create_prerequisite_cycle

            if would_create_prerequisite_cycle(self.course_id, self.prerequisite_course_id):
                raise ValidationError(
                    "Adding this prerequisite would create a circular dependency."
                )

    def __str__(self) -> str:
        return f"{self.course.course_code} requires {self.prerequisite_course.course_code}"


class CourseOffering(TimeStampedModel):
    """Specific semester section of a Course available for enrollment & grading."""

    class Status(models.TextChoices):
        OPEN = "open", "Open for Registration"
        CLOSED = "closed", "Closed"
        CANCELLED = "cancelled", "Cancelled"

    course = models.ForeignKey(
        Course, on_delete=models.RESTRICT, related_name="offerings"
    )
    semester = models.ForeignKey(
        Semester, on_delete=models.RESTRICT, related_name="course_offerings"
    )
    section_code = models.CharField(max_length=15, default="A")
    capacity = models.PositiveIntegerField(default=50)
    room = models.CharField(max_length=80, blank=True)
    schedule_summary = models.CharField(
        max_length=150, blank=True, help_text="e.g. Mon/Wed 08:30-10:00"
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.OPEN
    )

    class Meta:
        db_table = "course_offerings"
        ordering = ["-semester__start_date", "course__course_code", "section_code"]
        constraints = [
            models.UniqueConstraint(
                fields=["course", "semester", "section_code"],
                name="uq_course_semester_section",
            ),
            models.CheckConstraint(
                condition=Q(capacity__gt=0),
                name="chk_offering_capacity_positive",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.section_code:
            self.section_code = self.section_code.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.course.course_code} [Sec {self.section_code}] - {self.semester.name}"
