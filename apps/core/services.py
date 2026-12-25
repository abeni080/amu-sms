"""Shared core domain services."""
from decimal import Decimal
import json
from typing import Any

from django.db import transaction

from .models import AcademicSetting, IdSequence


def get_setting(key: str, default: Any = None) -> Any:
    """Retrieve a typed setting from AcademicSetting, falling back to default."""
    try:
        record = AcademicSetting.objects.get(setting_key=key)
    except AcademicSetting.DoesNotExist:
        return default

    raw = record.setting_value
    vtype = record.value_type
    try:
        if vtype == AcademicSetting.ValueType.INTEGER:
            return int(raw)
        if vtype == AcademicSetting.ValueType.DECIMAL:
            return Decimal(raw)
        if vtype == AcademicSetting.ValueType.BOOLEAN:
            return raw.strip().lower() in {"true", "1", "yes", "on"}
        if vtype == AcademicSetting.ValueType.JSON:
            return json.loads(raw)
        return raw
    except (ValueError, TypeError, json.JSONDecodeError):
        return default


def next_sequence_value(sequence_key: str) -> int:
    """Atomically increment and return the next integer value for sequence_key.

    Uses SELECT ... FOR UPDATE on PostgreSQL for collision-free concurrent ID generation.
    """
    with transaction.atomic():
        seq, _ = IdSequence.objects.select_for_update().get_or_create(
            sequence_key=sequence_key,
            defaults={"current_value": 0},
        )
        seq.current_value += 1
        seq.save(update_fields=["current_value", "updated_at"])
        return seq.current_value
