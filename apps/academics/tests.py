"""Phase 6 academic structure, prerequisite cycle check, semester activation, and RBAC tests."""
from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from apps.academics.models import (
    AcademicYear,
    College,
    Course,
    CourseOffering,
    CoursePrerequisite,
    Department,
    Semester,
)
from apps.academics.services import activate_semester, would_create_prerequisite_cycle
from apps.accounts.models import Role, User, UserRole
from apps.core.services import get_setting


class AcademicsModuleTests(TestCase):
    def setUp(self):
        call_command("seed_rbac", verbosity=0)
        self.registrar = User.objects.create_user(
            username="reg_acad", email="reg_acad@amu-sms.local", password="StrongPassword!123"
        )
        UserRole.objects.create(user=self.registrar, role=Role.objects.get(code="registrar"))

        self.student = User.objects.create_user(
            username="stu_acad", email="stu_acad@amu-sms.local", password="StrongPassword!123"
        )
        UserRole.objects.create(user=self.student, role=Role.objects.get(code="student"))

        self.college = College.objects.create(code="COL1", name="College One")
        self.dept = Department.objects.create(college=self.college, code="CS", name="Computer Science")
        self.c1 = Course.objects.create(department=self.dept, course_code="cs101", title="Intro", credit_hours=Decimal("3.0"))
        self.c2 = Course.objects.create(department=self.dept, course_code="CS201", title="DS", credit_hours=Decimal("4.0"))
        self.c3 = Course.objects.create(department=self.dept, course_code="CS301", title="OS", credit_hours=Decimal("3.0"))

        self.ay = AcademicYear.objects.create(label="2026/27", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1))
        self.sem1 = Semester.objects.create(
            academic_year=self.ay, term_number=1, name="Sem I",
            start_date=date(2026, 9, 1), end_date=date(2027, 1, 31), status=Semester.Status.PLANNED,
        )
        self.sem2 = Semester.objects.create(
            academic_year=self.ay, term_number=2, name="Sem II",
            start_date=date(2027, 2, 1), end_date=date(2027, 6, 30), status=Semester.Status.PLANNED,
        )

    def test_course_code_normalized_uppercase(self):
        self.assertEqual(self.c1.course_code, "CS101")

    def test_prerequisite_prevents_self_and_indirect_cycles(self):
        # Self loop blocked
        self_link = CoursePrerequisite(course=self.c1, prerequisite_course=self.c1)
        with self.assertRaises(ValidationError):
            self_link.full_clean()

        # CS201 requires CS101; CS301 requires CS201
        CoursePrerequisite.objects.create(course=self.c2, prerequisite_course=self.c1)
        CoursePrerequisite.objects.create(course=self.c3, prerequisite_course=self.c2)

        # CS101 requiring CS301 would form 3-node cycle CS101 -> CS301 -> CS201 -> CS101
        self.assertTrue(would_create_prerequisite_cycle(self.c1.pk, self.c3.pk))
        cycle_link = CoursePrerequisite(course=self.c1, prerequisite_course=self.c3)
        with self.assertRaises(ValidationError):
            cycle_link.full_clean()

    def test_semester_activation_updates_setting_and_closes_previous(self):
        activate_semester(self.sem1)
        self.sem1.refresh_from_db()
        self.assertEqual(self.sem1.status, Semester.Status.ACTIVE)
        self.assertEqual(get_setting("active_academic_period_label"), "2026/27 - Sem I")

        activate_semester(self.sem2)
        self.sem1.refresh_from_db()
        self.sem2.refresh_from_db()
        self.assertEqual(self.sem1.status, Semester.Status.CLOSED)
        self.assertEqual(self.sem2.status, Semester.Status.ACTIVE)

    def test_duplicate_offering_rejected(self):
        CourseOffering.objects.create(course=self.c1, semester=self.sem1, section_code="a", capacity=40)
        with self.assertRaises(IntegrityError):
            CourseOffering.objects.create(course=self.c1, semester=self.sem1, section_code="A", capacity=40)

    def test_rbac_student_read_only_registrar_can_manage(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse("academics:course_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("academics:course_add")).status_code, 403)
        self.assertEqual(self.client.get(reverse("academics:college_add")).status_code, 403)

        self.client.force_login(self.registrar)
        self.assertEqual(self.client.get(reverse("academics:course_add")).status_code, 200)
        resp = self.client.post(
            reverse("academics:prerequisite_add", args=[self.c2.pk]),
            {"prerequisite_course": self.c1.pk, "relation_type": "prerequisite", "min_grade_point": "0.00"},
        )
        self.assertRedirects(resp, reverse("academics:course_detail", args=[self.c2.pk]))
        self.assertTrue(CoursePrerequisite.objects.filter(course=self.c2, prerequisite_course=self.c1).exists())
