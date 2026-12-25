from django.contrib import admin

from .models import Student, StudentStatusHistory


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("student_id_number", "user", "department", "program", "current_year_level", "academic_status", "deleted_at")
    list_filter = ("department", "program", "academic_status", "current_year_level", "admission_year")
    search_fields = ("student_id_number", "user__username", "user__first_name", "user__last_name", "user__email")
    readonly_fields = ("created_at", "updated_at")


@admin.register(StudentStatusHistory)
class StudentStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ("student", "previous_status", "new_status", "semester", "changed_by", "created_at")
    list_filter = ("new_status",)
    search_fields = ("student__student_id_number", "reason")
    readonly_fields = [f.name for f in StudentStatusHistory._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
