"""Idempotent seeder for clearly labeled DEMO academic hierarchy & sample students."""
from datetime import date

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.academics.models import AcademicYear, College, Department, Program, Semester
from apps.core.models import AcademicSetting
from apps.students.models import Student
from apps.students.services import create_student_with_account


class Command(BaseCommand):
    help = "Seed clearly labeled DEMO colleges, departments, programs, academic calendar, and optional sample students."

    def add_arguments(self, parser):
        parser.add_argument(
            "--with-students",
            action="store_true",
            help="Also create 3 clearly labeled sample demo students.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        # Configurable DEMO ID pattern (until official AMU format is supplied)
        AcademicSetting.objects.get_or_create(
            setting_key="student_id_template",
            defaults={
                "setting_value": "DEMO/{DEPT}/{SEQ:04d}/{YY}",
                "value_type": AcademicSetting.ValueType.STRING,
                "category": "students",
                "description": "Configurable student ID template. DEMO format until official AMU format is supplied.",
                "is_demo_default": True,
            },
        )

        # Clearly labeled DEMO academic structure
        col_tech, _ = College.objects.get_or_create(
            code="DEMO-ENG",
            defaults={"name": "Institute of Technology (Demo)"},
        )
        col_sci, _ = College.objects.get_or_create(
            code="DEMO-SCI",
            defaults={"name": "College of Natural Sciences (Demo)"},
        )

        dept_cs, _ = Department.objects.get_or_create(
            code="CS",
            defaults={"college": col_tech, "name": "Computer Science (Demo)"},
        )
        dept_se, _ = Department.objects.get_or_create(
            code="SE",
            defaults={"college": col_tech, "name": "Software Engineering (Demo)"},
        )
        dept_math, _ = Department.objects.get_or_create(
            code="MATH",
            defaults={"college": col_sci, "name": "Mathematics (Demo)"},
        )

        prog_cs, _ = Program.objects.get_or_create(
            code="BSC-CS-REG",
            defaults={"department": dept_cs, "name": "Computer Science", "duration_years": 4, "total_credits_required": 144},
        )
        prog_se, _ = Program.objects.get_or_create(
            code="BSC-SE-REG",
            defaults={"department": dept_se, "name": "Software Engineering", "duration_years": 5, "total_credits_required": 175},
        )
        Program.objects.get_or_create(
            code="BSC-MATH-REG",
            defaults={"department": dept_math, "name": "Mathematics", "duration_years": 4, "total_credits_required": 135},
        )

        ay, _ = AcademicYear.objects.get_or_create(
            label="2026/2027 (Demo)",
            defaults={
                "start_date": date(2026, 9, 15),
                "end_date": date(2027, 7, 15),
                "is_current": True,
            },
        )
        sem1, _ = Semester.objects.get_or_create(
            academic_year=ay,
            term_number=1,
            defaults={
                "name": "Semester I (Demo)",
                "start_date": date(2026, 9, 15),
                "end_date": date(2027, 1, 31),
                "status": Semester.Status.ACTIVE,
            },
        )
        Semester.objects.get_or_create(
            academic_year=ay,
            term_number=2,
            defaults={
                "name": "Semester II (Demo)",
                "start_date": date(2027, 2, 15),
                "end_date": date(2027, 6, 30),
                "status": Semester.Status.PLANNED,
            },
        )

        self.stdout.write(
            self.style.SUCCESS("Seeded DEMO colleges, departments, programs, academic year, and semesters.")
        )

        if options["with_students"]:
            samples = [
                ("stu_demo_01", "stu.demo01@amu-sms.local", "Biniam", "Getachew", "Alemu", dept_cs, prog_cs, 2),
                ("stu_demo_02", "stu.demo02@amu-sms.local", "Tigist", "Mekonnen", "Desta", dept_se, prog_se, 1),
                ("stu_demo_03", "stu.demo03@amu-sms.local", "Yonas", "Haile", "Wolde", dept_cs, prog_cs, 3),
            ]
            self.stdout.write(self.style.WARNING("\nDEMO STUDENT ACCOUNTS:"))
            for uname, email, fn, mn, ln, dept, prog, yr in samples:
                if Student.objects.filter(user__username=uname).exists():
                    self.stdout.write(f"  - {uname}: already exists (skipped)")
                    continue
                student, temp_pw = create_student_with_account(
                    request=None,
                    user_data={
                        "username": uname,
                        "email": email,
                        "first_name": fn,
                        "middle_name": mn,
                        "last_name": ln,
                    },
                    student_data={
                        "department": dept,
                        "program": prog,
                        "admission_year": 2026 - (yr - 1),
                        "entry_semester": sem1,
                        "current_year_level": yr,
                        "nationality": "Ethiopian",
                    },
                )
                self.stdout.write(f"  - {student.student_id_number} | {uname} | temp pw: {temp_pw}")
