from django.contrib import admin

from .models import CourseRegistration


@admin.register(CourseRegistration)
class CourseRegistrationAdmin(admin.ModelAdmin):
    list_display = ("student", "course_offering", "semester", "status", "is_override", "registered_at")
    list_filter = ("semester", "status", "is_override")
    search_fields = ("student__student_id_number", "course_offering__course__course_code")
