"""Phase 10 tests: attendance percentages/auth, PDF & Excel exports, transcript IDOR, announcements & notifications."""
from datetime import date
from decimal import Decimal

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from apps.academics.models import AcademicYear, College, Course, CourseOffering, Department, Program, Semester
from apps.accounts.models import Role, User, UserRole
from apps.announcements.models import Announcement, Notification
from apps.attendance.models import AttendanceRecord, AttendanceSession
from apps.attendance.services import summarize_registration_attendance
from apps.core.models import AcademicSetting
from apps.grading.models import Grade, GradingScale
from apps.grading.services import recalculate_student_summaries
from apps.instructors.models import InstructorAssignment
from apps.instructors.services import create_instructor_with_account
from apps.registration.models import CourseRegistration
from apps.reports.exporters import _sanitize_excel_cell
from apps.students.services import create_student_with_account


class Phase10ModuleTests(TestCase):
    def setUp(self):
        call_command("seed_rbac", verbosity=0)
        call_command("seed_grading_demo", verbosity=0)

        col = College.objects.create(code="P10C", name="Phase 10 College")
        self.dept = Department.objects.create(college=col, code="CS", name="Computer Science")
        self.prog = Program.objects.create(department=self.dept, code="BSC-CS", name="BSc CS")
        ay = AcademicYear.objects.create(label="2026/27", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1))
        self.sem = Semester.objects.create(
            academic_year=ay, term_number=1, name="Sem I",
            start_date=date(2026, 9, 1), end_date=date(2027, 1, 31), status=Semester.Status.ACTIVE,
        )
        self.course = Course.objects.create(department=self.dept, course_code="CS101", title="Intro CS", credit_hours=Decimal("3.0"))
        self.offering = CourseOffering.objects.create(course=self.course, semester=self.sem, section_code="A", capacity=30)

        self.admin = User.objects.create_user(username="admin_p10", email="admin10@amu-sms.local", password="StrongPassword!123")
        UserRole.objects.create(user=self.admin, role=Role.objects.get(code="super_admin"))

        self.registrar = User.objects.create_user(username="reg_p10", email="reg10@amu-sms.local", password="StrongPassword!123")
        UserRole.objects.create(user=self.registrar, role=Role.objects.get(code="registrar"))

        self.inst1, _ = create_instructor_with_account(
            request=None,
            user_data={"username": "inst_p10_1", "email": "i101@amu-sms.local", "first_name": "Inst", "last_name": "One"},
            instructor_data={"department": self.dept},
        )
        self.inst1.user.must_change_password = False
        self.inst1.user.save(update_fields=["must_change_password"])
        InstructorAssignment.objects.create(instructor=self.inst1, course_offering=self.offering)

        self.inst2, _ = create_instructor_with_account(
            request=None,
            user_data={"username": "inst_p10_2", "email": "i102@amu-sms.local", "first_name": "Inst", "last_name": "Two"},
            instructor_data={"department": self.dept},
        )
        self.inst2.user.must_change_password = False
        self.inst2.user.save(update_fields=["must_change_password"])

        self.stu1, _ = create_student_with_account(
            request=None,
            user_data={"username": "stu_p10_1", "email": "s101@amu-sms.local", "first_name": "Abel", "last_name": "One"},
            student_data={"department": self.dept, "program": self.prog, "admission_year": 2026},
        )
        self.stu1.user.must_change_password = False
        self.stu1.user.save(update_fields=["must_change_password"])

        self.stu2, _ = create_student_with_account(
            request=None,
            user_data={"username": "stu_p10_2", "email": "s102@amu-sms.local", "first_name": "Sara", "last_name": "Two"},
            student_data={"department": self.dept, "program": self.prog, "admission_year": 2026},
        )
        self.stu2.user.must_change_password = False
        self.stu2.user.save(update_fields=["must_change_password"])

        self.reg1 = CourseRegistration.objects.create(
            student=self.stu1, course_offering=self.offering, semester=self.sem, status=CourseRegistration.Status.APPROVED
        )
        scale = GradingScale.objects.first()
        Grade.objects.create(
            registration=self.reg1, grading_scale=scale, total_score=Decimal("87.00"),
            letter_grade="A", grade_point=Decimal("4.00"), status=Grade.Status.PUBLISHED,
        )
        recalculate_student_summaries(self.stu1)

    def test_attendance_marking_percentage_and_object_auth(self):
        # Assigned instructor creates & marks 4 sessions (2 present, 2 absent => 50% < 75% low)
        self.client.force_login(self.inst1.user)
        resp = self.client.post(
            reverse("attendance:create_session", args=[self.offering.pk]),
            {"session_date": "2026-10-01", "session_type": "lecture", "topic": "Intro"},
        )
        session1 = AttendanceSession.objects.first()
        self.assertRedirects(resp, reverse("attendance:mark_session", args=[session1.pk]))
        self.client.post(reverse("attendance:mark_session", args=[session1.pk]), {f"status_{self.reg1.pk}": "present"})

        for d, st in [("2026-10-02", "present"), ("2026-10-03", "absent"), ("2026-10-04", "absent")]:
            s = AttendanceSession.objects.create(course_offering=self.offering, session_date=date.fromisoformat(d))
            AttendanceRecord.objects.create(attendance_session=s, registration=self.reg1, status=st)

        summary = summarize_registration_attendance(self.reg1)
        self.assertEqual(summary["percentage"], Decimal("50.00"))
        self.assertTrue(summary["is_low"])

        # Unassigned instructor blocked
        self.client.force_login(self.inst2.user)
        self.assertEqual(self.client.get(reverse("attendance:offering", args=[self.offering.pk])).status_code, 403)

        # Student sees own attendance summary
        self.client.force_login(self.stu1.user)
        r = self.client.get(reverse("attendance:my_attendance"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "50.00%")

    def test_reports_pdf_excel_and_transcript_idor(self):
        self.assertEqual(_sanitize_excel_cell("=CMD()"), "'=CMD()")

        self.client.force_login(self.registrar)
        # Student list PDF & Excel
        pdf_resp = self.client.get(reverse("reports:students"), {"format": "pdf"})
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp["Content-Type"], "application/pdf")
        self.assertTrue(pdf_resp.content.startswith(b"%PDF"))

        xlsx_resp = self.client.get(reverse("reports:students"), {"format": "xlsx"})
        self.assertEqual(xlsx_resp.status_code, 200)
        self.assertIn("spreadsheetml", xlsx_resp["Content-Type"])
        self.assertTrue(xlsx_resp.content.startswith(b"PK"))

        # Attendance PDF & Official Transcript PDF
        self.assertEqual(self.client.get(reverse("reports:attendance", args=[self.offering.pk]), {"format": "pdf"}).status_code, 200)
        official = self.client.get(reverse("reports:transcript", args=[self.stu1.pk]))
        self.assertContains(official, "OFFICIAL ACADEMIC TRANSCRIPT")
        self.assertEqual(self.client.get(reverse("reports:transcript", args=[self.stu1.pk]), {"format": "pdf"}).status_code, 200)

        # Student 1 gets UNOFFICIAL copy of own transcript, blocked from Student 2 & institutional reports
        self.client.force_login(self.stu1.user)
        unofficial = self.client.get(reverse("reports:transcript", args=[self.stu1.pk]))
        self.assertContains(unofficial, "UNOFFICIAL STUDENT COPY")
        self.assertEqual(self.client.get(reverse("reports:transcript", args=[self.stu2.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("reports:students")).status_code, 403)

    def test_announcements_dispatch_and_notification_mark_read(self):
        self.client.force_login(self.registrar)
        self.client.post(
            reverse("announcements:create"),
            {
                "title": "Registration Deadline Notice",
                "content": "Complete registration by Friday.",
                "target_scope": Announcement.TargetScope.ROLE,
                "target_value": "student",
                "priority": Announcement.Priority.IMPORTANT,
                "is_pinned": "on",
            },
        )
        self.assertEqual(Notification.objects.filter(user=self.stu1.user).count(), 1)
        self.assertEqual(Notification.objects.filter(user=self.inst1.user).count(), 0)

        # Student 2 cannot mark Student 1's notification read
        notif = Notification.objects.get(user=self.stu1.user)
        self.client.force_login(self.stu2.user)
        self.assertEqual(self.client.post(reverse("announcements:mark_read", args=[notif.pk])).status_code, 404)

        # Student 1 marks own notification read
        self.client.force_login(self.stu1.user)
        self.client.post(reverse("announcements:mark_read", args=[notif.pk]))
        notif.refresh_from_db()
        self.assertTrue(notif.is_read)

    def test_administration_settings_rbac(self):
        self.client.force_login(self.stu1.user)
        self.assertEqual(self.client.get(reverse("administration:settings")).status_code, 403)
        self.assertEqual(self.client.get(reverse("administration:backups")).status_code, 403)

        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("administration:settings")).status_code, 200)
        setting = AcademicSetting.objects.get(setting_key="max_failed_login_attempts")
        self.client.post(reverse("administration:setting_update", args=[setting.pk]), {"setting_value": "6"})
        setting.refresh_from_db()
        self.assertEqual(setting.setting_value, "6")
        self.assertFalse(setting.is_demo_default)
