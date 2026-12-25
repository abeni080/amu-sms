"""Abstract base models and system-wide configurable persistence tables."""
from django.conf import settings
from django.db import models
from django.utils import timezone


class TimeStampedModel(models.Model):
    """Abstract base providing creation and update timestamps."""

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class SoftDeleteQuerySet(models.QuerySet):
    def active(self):
        return self.filter(deleted_at__isnull=True)

    def deleted(self):
        return self.filter(deleted_at__isnull=False)


class SoftDeleteModel(TimeStampedModel):
    """Abstract base supporting soft deletion for auditable academic records."""

    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    objects = SoftDeleteQuerySet.as_manager()

    class Meta:
        abstract = True

    def soft_delete(self) -> None:
        self.deleted_at = timezone.now()
        self.save(update_fields=["deleted_at", "updated_at"])

    def restore(self) -> None:
        self.deleted_at = None
        self.save(update_fields=["deleted_at", "updated_at"])


class AcademicSetting(TimeStampedModel):
    """Configurable university rule/setting key-value store.

    Prevents hardcoding official AMU regulations until supplied.
    """

    class ValueType(models.TextChoices):
        STRING = "string", "String"
        INTEGER = "integer", "Integer"
        DECIMAL = "decimal", "Decimal"
        BOOLEAN = "boolean", "Boolean"
        JSON = "json", "JSON"

    setting_key = models.CharField(max_length=100, unique=True)
    setting_value = models.TextField(blank=True)
    value_type = models.CharField(
        max_length=20, choices=ValueType.choices, default=ValueType.STRING
    )
    category = models.CharField(max_length=50, default="general", db_index=True)
    description = models.TextField(blank=True)
    is_demo_default = models.BooleanField(
        default=True,
        help_text="True until confirmed against official AMU Senate Legislation.",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_settings",
    )

    class Meta:
        db_table = "academic_settings"
        ordering = ["category", "setting_key"]
        verbose_name = "Academic Setting"
        verbose_name_plural = "Academic Settings"

    def __str__(self) -> str:
        return f"{self.setting_key} = {self.setting_value}"


class IdSequence(models.Model):
    """Atomic row-locked counter table for generating unique IDs safely."""

    sequence_key = models.CharField(max_length=100, primary_key=True)
    current_value = models.PositiveBigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "id_sequences"
        verbose_name = "ID Sequence"
        verbose_name_plural = "ID Sequences"

    def __str__(self) -> str:
        return f"{self.sequence_key}: {self.current_value}"
