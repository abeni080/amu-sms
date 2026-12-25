"""Non-destructive command to remove '(Demo)' / 'Demo ' display labels from existing DB records.

Preserves ALL users, passwords, student IDs, employee IDs, enrollments, grades, and attendance intact.
"""
import re

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.academics.models import AcademicYear, College, Course, Department, Semester
from apps.core.models import AcademicSetting
from apps.grading.models import GradingScale, GradingScaleEntry, StudentSemesterSummary


def _clean_text(text: str) -> str:
    if not text:
        return text
    cleaned = re.sub(r"\s*\(Demo(?:\s+default)?\)", "", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"^Demo:\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^Demo\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^Demonstration\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


class Command(BaseCommand):
    help = "Safely strip '(Demo)' / 'Demo ' display labels from existing records without deleting any data."

    @transaction.atomic
    def handle(self, *args, **options):
        updated = 0

        # 1. Colleges, Departments, Academic Years, Semesters, Courses (display names/titles only)
        for model, field in (
            (College, "name"),
            (Department, "name"),
            (AcademicYear, "label"),
            (Semester, "name"),
            (Course, "title"),
        ):
            for obj in model.objects.all():
                old = getattr(obj, field)
                new = _clean_text(old)
                if new and new != old and not model.objects.exclude(pk=obj.pk).filter(**{field: new}).exists():
                    setattr(obj, field, new)
                    obj.save(update_fields=[field])
                    updated += 1

        # 2. Grading scale labels & descriptions
        for scale in GradingScale.objects.all():
            changed = False
            new_name = _clean_text(scale.name)
            if new_name and new_name != scale.name and not GradingScale.objects.exclude(pk=scale.pk).filter(name=new_name).exists():
                scale.name = new_name
                changed = True
            new_desc = _clean_text(scale.description).replace(" only.", ".")
            if new_desc != scale.description:
                scale.description = new_desc
                changed = True
            if scale.is_demo_default:
                scale.is_demo_default = False
                changed = True
            if changed:
                scale.save()
                updated += 1

        for entry in GradingScaleEntry.objects.all():
            new_desc = _clean_text(entry.description)
            if new_desc != entry.description:
                entry.description = new_desc
                entry.save(update_fields=["description"])
                updated += 1

        # 3. StudentSemesterSummary standing labels
        for summary in StudentSemesterSummary.objects.filter(standing_status__icontains="demo"):
            summary.standing_status = _clean_text(summary.standing_status)
            summary.save(update_fields=["standing_status"])
            updated += 1

        # 4. AcademicSetting labels (keeps all numeric/policy values untouched, only cleans wording & template prefix)
        for s in AcademicSetting.objects.all():
            changed = False
            new_desc = _clean_text(s.description)
            if new_desc != s.description:
                s.description = new_desc
                changed = True
            if s.setting_key == "active_academic_period_label":
                new_val = _clean_text(s.setting_value)
                if new_val != s.setting_value:
                    s.setting_value = new_val
                    changed = True
            if s.setting_key == "student_id_template" and s.setting_value.startswith("DEMO/"):
                s.setting_value = s.setting_value.replace("DEMO/", "AMU/", 1)
                changed = True
            if s.is_demo_default:
                s.is_demo_default = False
                changed = True
            if changed:
                s.save()
                updated += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Cleaned {updated} display label(s). Zero accounts, IDs, or academic records were deleted."
            )
        )
