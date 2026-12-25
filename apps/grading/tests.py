"""Phase 8 instructor authorization, grading workflow, GPA/CGPA, and history tests."""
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
from apps.grading.models import (
    Assessment,
    Grade,
    GradeModificationHistory,
    StudentSemesterSummary,
)
from apps.grading.services import (
    approve_offering_grades,
    modify_published_grade,
    publish_offering_grades,
    save_assessment_score,
    submit_offering_grades,
)
from apps.instructors.models import InstructorAssignment
from apps.instructors.services import create_instructor_with_account
from apps.registration.models import CourseRegistration
from apps.registration.services import validate_registration_eligibility
from apps.students.services import create_student_with_account


class GradingAndInstructorTests(TestCase):
    def setUp(self):
        call_command("seed_rbac", verbosity=0)
        call_command("seed_grading_demo", verbosity=0)

        col = College.objects.create(code="GCOL", name="Grade College")
        self.dept = Department.objects.create(college=col, code="CS", name="CS")
        self.prog = Program.objects.create(department=self.dept, code="BSC-CS", name="BSc CS")
        ay = AcademicYear.objects.create(label="2026/27", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1))
        self.sem1 = Semester.objects.create(
            academic_year=ay, term_number=1, name="Sem I",
            start_date=date(2026, 9, 1), end_date=date(2027, 1, 31), status=Semester.Status.ACTIVE,
        )
        self.sem2 = Semester.objects.create(
            academic_year=ay, term_number=2, name="Sem II",
            start_date=date(2027, 2, 1), end_date=date(2027, 6, 30), status=Semester.Status.PLANNED,
        )

        self.c1 = Course.objects.create(department=self.dept, course_code="CS101", title="Intro", credit_hours=Decimal("3.0"))
        self.c2 = Course.objects.create(department=self.dept, course_code="CS201", title="DS", credit_hours=Decimal("4.0"))
        CoursePrerequisite.objects.create(course=self.c2, prerequisite_course=self.c1)

        self.off1 = CourseOffering.objects.create(course=self.c1, semester=self.sem1, section_code="A", capacity=30)
        self.off2 = CourseOffering.objects.create(course=self.c2, semester=self.sem2, section_code="A", capacity=30)

        self.inst1, _ = create_instructor_with_account(
            request=None,
            user_data={"username": "inst_1", "email": "i1@amu-sms.local", "first_name": "Inst", "last_name": "One"},
            instructor_data={"department": self.dept},
        )
        self.inst1.user.must_change_password = False
        self.inst1.user.save(update_fields=["must_change_password"])

        self.inst2, _ = create_instructor_with_account(
            request=None,
            user_data={"username": "inst_2", "email": "i2@amu-sms.local", "first_name": "Inst", "last_name": "Two"},
            instructor_data={"department": self.dept},
        )
        self.inst2.user.must_change_password = False
        self.inst2.user.save(update_fields=["must_change_password"])

        InstructorAssignment.objects.create(instructor=self.inst1, course_offering=self.off1)

        self.registrar = User.objects.create_user(username="reg_g", email="reg_g@amu-sms.local", password="StrongPassword!123")
        UserRole.objects.create(user=self.registrar, role=Role.objects.get(code="registrar"))

        self.student, _ = create_student_with_account(
            request=None,
            user_data={"username": "stu_g", "email": "stug@amu-sms.local", "first_name": "Stu", "last_name": "G"},
            student_data={"department": self.dept, "program": self.prog, "admission_year": 2026},
        )
        self.student.user.must_change_password = False
        self.student.user.save(update_fields=["must_change_password"])

        self.reg1 = CourseRegistration.objects.create(
            student=self.student, course_offering=self.off1, semester=self.sem1, status=CourseRegistration.Status.APPROVED
        )
        self.reg2 = CourseRegistration.objects.create(
            student=self.student, course_offering=self.off2, semester=self.sem2, status=CourseRegistration.Status.APPROVED
        )

    def test_instructor_object_level_auth_and_student_blocked(self):
        # Assigned instructor allowed
        self.client.force_login(self.inst1.user)
        self.assertEqual(self.client.get(reverse("grading:gradebook", args=[self.off1.pk])).status_code, 200)

        # Unassigned instructor blocked (403)
        self.client.force_login(self.inst2.user)
        self.assertEqual(self.client.get(reverse("grading:gradebook", args=[self.off1.pk])).status_code, 403)

        # Student blocked (403)
        self.client.force_login(self.student.user)
        self.assertEqual(self.client.get(reverse("grading:home")).status_code, 403)

    def test_full_workflow_gpa_cgpa_and_immutable_history(self):
        mid1 = Assessment.objects.create(course_offering=self.off1, title="Mid", category="midterm", max_score=Decimal("40"), weight_percent=Decimal("40"))
        fin1 = Assessment.objects.create(course_offering=self.off1, title="Final", category="final", max_score=Decimal("60"), weight_percent=Decimal("60"))

        # Reject score exceeding max_score
        with self.assertRaises(ValidationError):
            save_assessment_score(request=None, assessment=mid1, registration=self.reg1, score_value=Decimal("45"))

        # 36/40 * 40 = 36; 50/60 * 60 = 50 -> Total = 86.00 -> A (4.00)
        save_assessment_score(request=None, assessment=mid1, registration=self.reg1, score_value=Decimal("36"))
        save_assessment_score(request=None, assessment=fin1, registration=self.reg1, score_value=Decimal("50"))

        class _Req:
            def __init__(self, user):
                self.user = user
                self.META = {}

        # Submit -> Approve -> Publish
        self.assertEqual(submit_offering_grades(request=_Req(self.inst1.user), offering=self.off1), 1)
        self.assertEqual(approve_offering_grades(request=_Req(self.registrar), offering=self.off1), 1)
        self.assertEqual(publish_offering_grades(request=_Req(self.registrar), offering=self.off1), 1)

        g1 = Grade.objects.get(registration=self.reg1)
        self.assertEqual((g1.total_score, g1.letter_grade, g1.grade_point), (Decimal("86.00"), "A", Decimal("4.00")))

        # Sem 1 GPA & CGPA = 4.00
        s1 = StudentSemesterSummary.objects.get(student=self.student, semester=self.sem1)
        self.assertEqual((s1.semester_gpa, s1.cgpa), (Decimal("4.00"), Decimal("4.00")))

        # Direct score edits blocked after publish
        with self.assertRaises(ValidationError):
            save_assessment_score(request=None, assessment=mid1, registration=self.reg1, score_value=Decimal("20"))

        # Sem 2: CS201 (4 cr) -> 70.00 -> B (3.00)
        a2 = Assessment.objects.create(course_offering=self.off2, title="Exam", category="final", max_score=Decimal("100"), weight_percent=Decimal("100"))
        save_assessment_score(request=None, assessment=a2, registration=self.reg2, score_value=Decimal("70"))
        submit_offering_grades(request=_Req(self.registrar), offering=self.off2)
        approve_offering_grades(request=_Req(self.registrar), offering=self.off2)
        publish_offering_grades(request=_Req(self.registrar), offering=self.off2)

        # Cumulative: (3*4.00 + 4*3.00) / (3+4) = 24 / 7 = 3.43
        s2 = StudentSemesterSummary.objects.get(student=self.student, semester=self.sem2)
        self.assertEqual(s2.semester_gpa, Decimal("3.00"))
        self.assertEqual(s2.cgpa, Decimal("3.43"))

        # Authorized post-publish revision: CS101 revised to 70 (B = 3.00) -> CGPA becomes 3.00
        modify_published_grade(
            request=_Req(self.registrar), grade=g1, new_total_score=Decimal("70"), reason="Re-grade panel approved"
        )
        s2.refresh_from_db()
        self.assertEqual(s2.cgpa, Decimal("3.00"))

        # History is append-only
        hist = GradeModificationHistory.objects.filter(entity_type="Grade", entity_id=g1.pk).first()
        self.assertIsNotNone(hist)
        hist.reason = "tampered"
        with self.assertRaises(ValidationError):
            hist.save()
        with self.assertRaises(ValidationError):
            hist.delete()

        # Phase 7 prerequisite integration recognizes published passing Grade for CS101
        self.sem2.status = Semester.Status.ACTIVE
        self.sem2.save(update_fields=["status"])
        # New offering in a fresh semester verifies prerequisite satisfaction via published Grade
        sem3 = Semester.objects.create(
            academic_year=self.sem2.academic_year, term_number=3, name="Summer",
            start_date=date(2027, 7, 2), end_date=date(2027, 8, 30), status=Semester.Status.ACTIVE,
        )
        off2_next = CourseOffering.objects.create(course=self.c2, semester=sem3, section_code="A", capacity=20)
        errors, _ = validate_registration_eligibility(self.student, off2_next)
        self.assertEqual(errors, [])

    def test_student_dashboard_and_results_hide_unpublished_grades(self):
        from apps.grading.models import GradingScale

        scale = GradingScale.objects.first()
        # CS101 is DRAFT (must NOT leak to student)
        Grade.objects.create(
            registration=self.reg1,
            grading_scale=scale,
            total_score=Decimal("52.00"),
            letter_grade="C",
            grade_point=Decimal("2.00"),
            status=Grade.Status.DRAFT,
        )
        # CS201 is PUBLISHED (must appear)
        Grade.objects.create(
            registration=self.reg2,
            grading_scale=scale,
            total_score=Decimal("88.00"),
            letter_grade="A",
            grade_point=Decimal("4.00"),
            status=Grade.Status.PUBLISHED,
        )
        from apps.grading.services import recalculate_student_summaries

        recalculate_student_summaries(self.student)

        self.client.force_login(self.student.user)
        # Check personalized student dashboard
        dash_resp = self.client.get(reverse("core:dashboard"))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertContains(dash_resp, self.student.student_id_number)
        self.assertContains(dash_resp, "CS201")
        self.assertContains(dash_resp, "gpaChartData")
        self.assertContains(dash_resp, "4.00")

        # Check dedicated /grading/my-results/ hides draft CS101 grade completely
        res_resp = self.client.get(reverse("grading:my_results"))
        self.assertEqual(res_resp.status_code, 200)
        self.assertContains(res_resp, "CS201")
        self.assertNotContains(res_resp, "52.00")
        self.assertNotContains(res_resp, "CS101")

        # Staff without student view_own permission cannot view student results page as 403
        self.client.force_login(self.registrar)
        self.assertEqual(self.client.get(reverse("grading:my_results")).status_code, 403)
