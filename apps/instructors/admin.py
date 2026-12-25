from django.contrib import admin

from .models import Instructor, InstructorAssignment


@admin.register(Instructor)
class InstructorAdmin(admin.ModelAdmin):
    list_display = ("employee_id", "user", "department", "academic_rank", "employment_status")
    list_filter = ("department", "employment_status")
    search_fields = ("employee_id", "user__username", "user__first_name", "user__last_name")


@admin.register(InstructorAssignment)
class InstructorAssignmentAdmin(admin.ModelAdmin):
    list_display = ("instructor", "course_offering", "assignment_role", "created_at")
    list_filter = ("assignment_role",)
