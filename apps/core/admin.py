from django.contrib import admin

from .models import AcademicSetting, IdSequence


@admin.register(AcademicSetting)
class AcademicSettingAdmin(admin.ModelAdmin):
    list_display = ("setting_key", "setting_value", "value_type", "category", "is_demo_default", "updated_at")
    list_filter = ("category", "value_type", "is_demo_default")
    search_fields = ("setting_key", "description")
    readonly_fields = ("created_at", "updated_at")


@admin.register(IdSequence)
class IdSequenceAdmin(admin.ModelAdmin):
    list_display = ("sequence_key", "current_value", "updated_at")
    search_fields = ("sequence_key",)
    readonly_fields = ("updated_at",)
