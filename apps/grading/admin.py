from django.contrib import admin

from .models import (
    Assessment,
    AssessmentScore,
    Grade,
    GradeModificationHistory,
    GradingScale,
    GradingScaleEntry,
    StudentSemesterSummary,
)


class GradingScaleEntryInline(admin.TabularInline):
    model = GradingScaleEntry
    extra = 0


@admin.register(GradingScale)
class GradingScaleAdmin(admin.ModelAdmin):
    list_display = ("name", "max_gpa_point", "is_default", "is_active", "is_demo_default")
    inlines = [GradingScaleEntryInline]


@admin.register(Assessment)
class AssessmentAdmin(admin.ModelAdmin):
    list_display = ("title", "course_offering", "category", "max_score", "weight_percent")
    list_filter = ("category",)


@admin.register(AssessmentScore)
class AssessmentScoreAdmin(admin.ModelAdmin):
    list_display = ("registration", "assessment", "score", "updated_at")


@admin.register(Grade)
class GradeAdmin(admin.ModelAdmin):
    list_display = ("registration", "total_score", "letter_grade", "grade_point", "status")
    list_filter = ("status", "letter_grade")


@admin.register(GradeModificationHistory)
class GradeModificationHistoryAdmin(admin.ModelAdmin):
    list_display = ("created_at", "entity_type", "entity_id", "registration", "modified_by")
    readonly_fields = [f.name for f in GradeModificationHistory._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(StudentSemesterSummary)
class StudentSemesterSummaryAdmin(admin.ModelAdmin):
    list_display = ("student", "semester", "semester_gpa", "cgpa", "standing_status")
    list_filter = ("semester", "standing_status")
