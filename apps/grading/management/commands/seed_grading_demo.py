"""Idempotent seeder for clearly labeled DEMO configurable grading scale."""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.core.models import AcademicSetting
from apps.grading.models import GradingScale, GradingScaleEntry


DEMO_SCALE_ENTRIES = [
    ("A+", Decimal("90.00"), Decimal("100.00"), Decimal("4.00"), True, True, "Demo: Excellent"),
    ("A", Decimal("85.00"), Decimal("89.99"), Decimal("4.00"), True, True, "Demo: Excellent"),
    ("A-", Decimal("80.00"), Decimal("84.99"), Decimal("3.75"), True, True, "Demo: Very Good"),
    ("B+", Decimal("75.00"), Decimal("79.99"), Decimal("3.50"), True, True, "Demo: Good"),
    ("B", Decimal("70.00"), Decimal("74.99"), Decimal("3.00"), True, True, "Demo: Good"),
    ("B-", Decimal("65.00"), Decimal("69.99"), Decimal("2.75"), True, True, "Demo: Satisfactory"),
    ("C+", Decimal("60.00"), Decimal("64.99"), Decimal("2.50"), True, True, "Demo: Satisfactory"),
    ("C", Decimal("50.00"), Decimal("59.99"), Decimal("2.00"), True, True, "Demo: Pass"),
    ("C-", Decimal("45.00"), Decimal("49.99"), Decimal("1.75"), True, True, "Demo: Conditional Pass"),
    ("D", Decimal("40.00"), Decimal("44.99"), Decimal("1.00"), True, True, "Demo: Marginal Pass"),
    ("F", Decimal("0.00"), Decimal("39.99"), Decimal("0.00"), False, True, "Demo: Fail"),
]


class Command(BaseCommand):
    help = "Seed a clearly labeled DEMO configurable 4.0 grading scale (not official AMU regulation)."

    @transaction.atomic
    def handle(self, *args, **options):
        AcademicSetting.objects.get_or_create(
            setting_key="gpa_probation_threshold",
            defaults={
                "setting_value": "2.00",
                "value_type": AcademicSetting.ValueType.DECIMAL,
                "category": "grading",
                "description": "Configurable CGPA threshold for warning/probation (Demo default).",
                "is_demo_default": True,
            },
        )
        scale, _ = GradingScale.objects.get_or_create(
            name="Demo 4.0 Grading Scale (Configurable)",
            defaults={
                "description": "Demonstration grading scale only. Update in Admin once official AMU Senate rules are provided.",
                "max_gpa_point": Decimal("4.00"),
                "is_default": True,
                "is_active": True,
                "is_demo_default": True,
            },
        )
        for letter, mn, mx, gp, passing, counts, desc in DEMO_SCALE_ENTRIES:
            GradingScaleEntry.objects.get_or_create(
                grading_scale=scale,
                letter_grade=letter,
                defaults={
                    "min_score": mn,
                    "max_score": mx,
                    "grade_point": gp,
                    "is_passing": passing,
                    "counts_in_gpa": counts,
                    "description": desc,
                },
            )
        self.stdout.write(self.style.SUCCESS("Seeded DEMO configurable 4.0 grading scale."))
