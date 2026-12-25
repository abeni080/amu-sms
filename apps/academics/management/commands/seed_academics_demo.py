"""Idempotent seeder for clearly labeled DEMO courses, prerequisites, and offerings."""
from decimal import Decimal

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.academics.models import (
    Course,
    CourseOffering,
    CoursePrerequisite,
    Department,
    Program,
    ProgramCourse,
    Semester,
)


class Command(BaseCommand):
    help = "Seed DEMO courses, prerequisite chains, curriculum mappings, and active offerings."

    @transaction.atomic
    def handle(self, *args, **options):
        if not Department.objects.exists():
            call_command("seed_students_demo", verbosity=0)

        dept_cs = Department.objects.get(code="CS")
        dept_math = Department.objects.filter(code="MATH").first() or dept_cs
        prog_cs = Program.objects.filter(code="BSC-CS-REG").first()
        active_sem = Semester.objects.filter(status=Semester.Status.ACTIVE).first() or Semester.objects.first()

        specs = [
            ("CS101", "Introduction to Programming (Demo)", dept_cs, Decimal("3.0"), 2, 3, 0, Course.CourseType.CORE),
            ("CS201", "Data Structures and Algorithms (Demo)", dept_cs, Decimal("4.0"), 3, 3, 0, Course.CourseType.CORE),
            ("CS202", "Database Systems (Demo)", dept_cs, Decimal("4.0"), 3, 3, 0, Course.CourseType.CORE),
            ("CS301", "Operating Systems (Demo)", dept_cs, Decimal("3.0"), 3, 0, 1, Course.CourseType.CORE),
            ("CS305", "Web Application Engineering (Demo)", dept_cs, Decimal("3.0"), 2, 3, 0, Course.CourseType.ELECTIVE),
            ("MATH101", "Calculus I (Demo)", dept_math, Decimal("4.0"), 3, 0, 2, Course.CourseType.COMMON),
        ]

        courses = {}
        for code, title, dept, cr, lec, lab, tut, ctype in specs:
            c, _ = Course.objects.get_or_create(
                course_code=code,
                defaults={
                    "title": title,
                    "department": dept,
                    "credit_hours": cr,
                    "lecture_hours": lec,
                    "lab_hours": lab,
                    "tutorial_hours": tut,
                    "course_type": ctype,
                },
            )
            courses[code] = c

        # Prerequisite chain: CS101 -> CS201 -> CS301; CS101 -> CS202; CS202 -> CS305
        prereq_pairs = [
            ("CS201", "CS101"),
            ("CS202", "CS101"),
            ("CS301", "CS201"),
            ("CS305", "CS202"),
        ]
        for target_code, req_code in prereq_pairs:
            CoursePrerequisite.objects.get_or_create(
                course=courses[target_code],
                prerequisite_course=courses[req_code],
                defaults={"relation_type": CoursePrerequisite.RelationType.PREREQUISITE},
            )

        # Curriculum mapping for BSc CS (Demo)
        if prog_cs:
            curriculum = [
                ("CS101", 1, 1, False),
                ("MATH101", 1, 1, False),
                ("CS201", 2, 1, False),
                ("CS202", 2, 1, False),
                ("CS301", 3, 1, False),
                ("CS305", 3, 1, True),
            ]
            for code, yr, sem_num, elec in curriculum:
                ProgramCourse.objects.get_or_create(
                    program=prog_cs,
                    course=courses[code],
                    defaults={"year_level": yr, "semester_number": sem_num, "is_elective": elec},
                )

        # Active semester offerings
        if active_sem:
            for code, room, sched in [
                ("CS101", "B101", "Mon/Wed 08:30-10:00"),
                ("CS201", "B204", "Tue/Thu 10:15-11:45"),
                ("CS202", "Lab-2", "Mon/Wed 14:00-15:30"),
                ("CS301", "B302", "Tue/Thu 08:30-10:00"),
                ("CS305", "Lab-1", "Fri 09:00-12:00"),
                ("MATH101", "Hall-A", "Mon/Wed/Fri 10:15-11:15"),
            ]:
                CourseOffering.objects.get_or_create(
                    course=courses[code],
                    semester=active_sem,
                    section_code="A",
                    defaults={"capacity": 50, "room": room, "schedule_summary": sched},
                )

        self.stdout.write(self.style.SUCCESS("Seeded DEMO courses, prerequisites, curriculum, and offerings."))
