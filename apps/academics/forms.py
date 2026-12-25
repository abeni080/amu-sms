"""Forms for colleges, departments, programs, calendar, courses, prerequisites, and offerings."""
from django import forms

from apps.accounts.forms import BootstrapFormMixin

from .models import (
    AcademicYear,
    College,
    Course,
    CourseOffering,
    CoursePrerequisite,
    Department,
    Program,
    ProgramCourse,
    Semester,
)


class CollegeForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = College
        fields = ("code", "name", "description", "is_active")
        widgets = {"description": forms.Textarea(attrs={"rows": 2})}


class DepartmentForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Department
        fields = ("college", "code", "name", "description", "is_active")
        widgets = {"description": forms.Textarea(attrs={"rows": 2})}


class ProgramForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Program
        fields = (
            "department",
            "code",
            "name",
            "degree_level",
            "admission_type",
            "duration_years",
            "total_credits_required",
            "is_active",
        )


class AcademicYearForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = AcademicYear
        fields = ("label", "start_date", "end_date", "is_current")
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
        }


class SemesterForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Semester
        fields = (
            "academic_year",
            "term_number",
            "name",
            "start_date",
            "end_date",
            "reg_open_at",
            "reg_close_at",
            "add_drop_close_at",
            "grade_submit_close_at",
            "status",
        )
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
            "reg_open_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "reg_close_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "add_drop_close_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "grade_submit_close_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }


class CourseForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Course
        fields = (
            "department",
            "course_code",
            "title",
            "credit_hours",
            "lecture_hours",
            "lab_hours",
            "tutorial_hours",
            "course_type",
            "description",
            "is_active",
        )
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


class CoursePrerequisiteForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = CoursePrerequisite
        fields = ("prerequisite_course", "relation_type", "min_grade_point")

    def __init__(self, course: Course, *args, **kwargs):
        self.course = course
        super().__init__(*args, **kwargs)
        self.fields["prerequisite_course"].queryset = Course.objects.exclude(
            pk=course.pk
        ).order_by("course_code")

    def clean(self):
        cleaned = super().clean()
        prereq = cleaned.get("prerequisite_course")
        if prereq:
            candidate = CoursePrerequisite(
                course=self.course,
                prerequisite_course=prereq,
                relation_type=cleaned.get("relation_type", CoursePrerequisite.RelationType.PREREQUISITE),
                min_grade_point=cleaned.get("min_grade_point") or 0,
            )
            candidate.clean()
        return cleaned


class ProgramCourseForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = ProgramCourse
        fields = ("program", "year_level", "semester_number", "is_elective")


class CourseOfferingForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = CourseOffering
        fields = (
            "course",
            "semester",
            "section_code",
            "capacity",
            "room",
            "schedule_summary",
            "status",
        )
