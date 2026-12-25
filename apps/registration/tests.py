"""Phase 7 course registration validation, prerequisite, credit limit, capacity, and RBAC tests."""
from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from apps.academics.models import (
    AcademicYear,
    College,
    Course,
    CourseOffering,
    CoursePrerequisite,
    Department,
    Program,
    Semester,
)
from apps.accounts.models import Role, User, UserRole
from apps.core.models import AcademicSetting
from apps.registration.models import CourseRegistration
from apps.registration.services import register_student_for_offering
from apps.students.models import Student
from apps.students.services import create_student_with_account


class CourseRegistrationTests(TestCase):
    def setUp(self):
        call_command("seed_rbac", verbosity=0)
        self.college = College.objects.create(code="COL", name="Test College")
        self.dept = Department.objects.create(college=self.college, code="CS", name="CS")
        self.prog = Program.objects.create(department=self.dept, code="BSC-CS", name="BSc CS")
        self.ay = AcademicYear.objects.create(label="2026/27", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1))
        self.sem = Semester.objects.create(
            academic_year=self.ay, term_number=1, name="Sem I",
            start_date=date(2026, 9, 1), end_date=date(2027, 1, 31), status=Semester.Status.ACTIVE,
        )

        self.c101 = Course.objects.create(department=self.dept, course_code="CS101", title="Intro", credit_hours=Decimal("4.0"))
        self.c201 = Course.objects.create(department=self.dept, course_code="CS201", title="DS", credit_hours=Decimal("4.0"))
        CoursePrerequisite.objects.create(course=self.c201, prerequisite_course=self.c101)

        self.off_101_a = CourseOffering.objects.create(course=self.c101, semester=self.sem, section_code="A", capacity=1)
        self.off_101_b = CourseOffering.objects.create(course=self.c101, semester=self.sem, section_code="B", capacity=2)
        self.off_201_a = CourseOffering.objects.create(course=self.c201, semester=self.sem, section_code="A", capacity=2)

        self.registrar = User.objects.create_user(username="reg_r", email="reg_r@amu-sms.local", password="StrongPassword!123")
        UserRole.objects.create(user=self.registrar, role=Role.objects.get(code="registrar"))

        self.stu1, _ = create_student_with_account(
            request=None,
            user_data={"username": "stu_r1", "email": "r1@amu-sms.local", "first_name": "One", "last_name": "Stu"},
            student_data={"department": self.dept, "program": self.prog, "admission_year": 2026},
        )
        self.stu1.user.must_change_password = False
        self.stu1.user.save(update_fields=["must_change_password"])

        self.stu2, _ = create_student_with_account(
            request=None,
            user_data={"username": "stu_r2", "email": "r2@amu-sms.local", "first_name": "Two", "last_name": "Stu"},
            student_data={"department": self.dept, "program": self.prog, "admission_year": 2026},
        )
        self.stu2.user.must_change_password = False
        self.stu2.user.save(update_fields=["must_change_password"])

    def test_duplicate_and_cross_section_prevention(self):
        register_student_for_offering(request=None, student=self.stu1, offering_id=self.off_101_a.pk)
        with self.assertRaises(ValidationError):
            register_student_for_offering(request=None, student=self.stu1, offering_id=self.off_101_a.pk)
        with self.assertRaises(ValidationError):
            register_student_for_offering(request=None, student=self.stu1, offering_id=self.off_101_b.pk)

    def test_prerequisite_blocks_then_allows_when_completed(self):
        with self.assertRaises(ValidationError) as ctx:
            register_student_for_offering(request=None, student=self.stu1, offering_id=self.off_201_a.pk)
        self.assertIn("CS101", str(ctx.exception))

        # Mark CS101 as completed -> CS201 now allowed
        CourseRegistration.objects.create(
            student=self.stu1, course_offering=self.off_101_b, semester=self.sem,
            status=CourseRegistration.Status.COMPLETED,
        )
        reg = register_student_for_offering(request=None, student=self.stu1, offering_id=self.off_201_a.pk)
        self.assertEqual(reg.status, CourseRegistration.Status.PENDING)

    def test_capacity_and_credit_limit_enforcement(self):
        # Capacity = 1 on off_101_a
        register_student_for_offering(request=None, student=self.stu1, offering_id=self.off_101_a.pk)
        with self.assertRaises(ValidationError) as ctx:
            register_student_for_offering(request=None, student=self.stu2, offering_id=self.off_101_a.pk)
        self.assertIn("full", str(ctx.exception).lower())

        # Max credits = 3 -> blocks 4-credit course
        AcademicSetting.objects.update_or_create(
            setting_key="reg_max_credits",
            defaults={"setting_value": "3", "value_type": "integer", "category": "registration"},
        )
        with self.assertRaises(ValidationError) as ctx:
            register_student_for_offering(request=None, student=self.stu2, offering_id=self.off_101_b.pk)
        self.assertIn("Credit limit", str(ctx.exception))

    def test_suspended_student_blocked_and_override_works(self):
        self.stu1.academic_status = Student.AcademicStatus.SUSPENDED
        self.stu1.save(update_fields=["academic_status"])
        with self.assertRaises(ValidationError):
            register_student_for_offering(request=None, student=self.stu1, offering_id=self.off_201_a.pk)

        self.client.force_login(self.registrar)
        resp = self.client.post(
            reverse("registration:override"),
            {"student": self.stu1.pk, "offering": self.off_201_a.pk, "override_reason": "Dean exception #12"},
        )
        self.assertRedirects(resp, reverse("registration:manage"))
        self.assertTrue(
            CourseRegistration.objects.filter(
                student=self.stu1, course_offering=self.off_201_a, is_override=True,
                status=CourseRegistration.Status.APPROVED,
            ).exists()
        )

    def test_approval_drop_and_rbac(self):
        self.client.force_login(self.stu1.user)
        # Student cannot access approval queue
        self.assertEqual(self.client.get(reverse("registration:manage")).status_code, 403)
        self.client.post(reverse("registration:enroll", args=[self.off_101_a.pk]))
        reg = CourseRegistration.objects.get(student=self.stu1, course_offering=self.off_101_a)
        self.assertEqual(reg.status, CourseRegistration.Status.PENDING)

        # Student 2 cannot drop Student 1's registration
        self.client.force_login(self.stu2.user)
        self.assertEqual(self.client.post(reverse("registration:drop", args=[reg.pk])).status_code, 403)

        # Registrar approves
        self.client.force_login(self.registrar)
        self.client.post(reverse("registration:approve", args=[reg.pk]))
        reg.refresh_from_db()
        self.assertEqual(reg.status, CourseRegistration.Status.APPROVED)

        # Student 1 drops own registration
        self.client.force_login(self.stu1.user)
        self.client.post(reverse("registration:drop", args=[reg.pk]))
        reg.refresh_from_db()
        self.assertEqual(reg.status, CourseRegistration.Status.DROPPED)
