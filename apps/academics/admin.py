from django.contrib import admin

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


@admin.register(College)
class CollegeAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_active")
    search_fields = ("code", "name")


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "college", "is_active")
    list_filter = ("college", "is_active")
    search_fields = ("code", "name")


@admin.register(Program)
class ProgramAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "department", "degree_level", "admission_type", "duration_years", "is_active")
    list_filter = ("department", "degree_level", "admission_type", "is_active")
    search_fields = ("code", "name")


@admin.register(AcademicYear)
class AcademicYearAdmin(admin.ModelAdmin):
    list_display = ("label", "start_date", "end_date", "is_current")


@admin.register(Semester)
class SemesterAdmin(admin.ModelAdmin):
    list_display = ("name", "academic_year", "term_number", "start_date", "end_date", "status")
    list_filter = ("academic_year", "status")


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("course_code", "title", "department", "credit_hours", "course_type", "is_active")
    list_filter = ("department", "course_type", "is_active")
    search_fields = ("course_code", "title")


@admin.register(ProgramCourse)
class ProgramCourseAdmin(admin.ModelAdmin):
    list_display = ("program", "course", "year_level", "semester_number", "is_elective")
    list_filter = ("program", "year_level")


@admin.register(CoursePrerequisite)
class CoursePrerequisiteAdmin(admin.ModelAdmin):
    list_display = ("course", "prerequisite_course", "relation_type", "min_grade_point")


@admin.register(CourseOffering)
class CourseOfferingAdmin(admin.ModelAdmin):
    list_display = ("course", "semester", "section_code", "capacity", "status")
    list_filter = ("semester", "status")
    search_fields = ("course__course_code", "course__title")
