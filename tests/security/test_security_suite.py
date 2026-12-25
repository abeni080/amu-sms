"""Phase 11 Automated Security Test Suite (OWASP baseline).

Covers CSRF, stored/reflected XSS, SQLi resilience, 5-role RBAC/IDOR matrix,
open redirects, upload hardening, Argon2id hashing, formula injection, and headers.
"""
from datetime import date
from decimal import Decimal
from io import BytesIO

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from PIL import Image

from apps.academics.models import AcademicYear, College, Course, CourseOffering, Department, Program, Semester
from apps.accounts.models import Role, User, UserRole
from apps.announcements.models import Announcement, Notification
from apps.core.models import AcademicSetting
from apps.instructors.models import InstructorAssignment
from apps.instructors.services import create_instructor_with_account
from apps.registration.models import CourseRegistration
from apps.reports.exporters import _sanitize_excel_cell
from apps.students.services import create_student_with_account


class SecurityAuditTests(TestCase):
    def setUp(self):
        call_command("seed_rbac", verbosity=0)
        call_command("seed_grading_demo", verbosity=0)

        col = College.objects.create(code="SECC", name="Security Test College")
        self.dept = Department.objects.create(college=col, code="CS", name="CS")
        self.prog = Program.objects.create(department=self.dept, code="BSC-CS", name="BSc CS")
        ay = AcademicYear.objects.create(label="2026/27", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1))
        self.sem = Semester.objects.create(
            academic_year=ay, term_number=1, name="Sem I",
            start_date=date(2026, 9, 1), end_date=date(2027, 1, 31), status=Semester.Status.ACTIVE,
        )
        self.course = Course.objects.create(department=self.dept, course_code="SEC101", title="Sec", credit_hours=Decimal("3.0"))
        self.offering = CourseOffering.objects.create(course=self.course, semester=self.sem, section_code="A", capacity=30)

        self.pw = "SecAuditPass!2026"
        self.admin = User.objects.create_user(username="sec_admin", email="sa@amu.local", password=self.pw)
        UserRole.objects.create(user=self.admin, role=Role.objects.get(code="super_admin"))

        self.registrar = User.objects.create_user(username="sec_reg", email="sr@amu.local", password=self.pw)
        UserRole.objects.create(user=self.registrar, role=Role.objects.get(code="registrar"))

        self.dept_head = User.objects.create_user(username="sec_dh", email="dh@amu.local", password=self.pw)
        UserRole.objects.create(user=self.dept_head, role=Role.objects.get(code="department_head"))

        self.inst, _ = create_instructor_with_account(
            request=None,
            user_data={"username": "sec_inst", "email": "si@amu.local", "first_name": "Inst", "last_name": "Sec"},
            instructor_data={"department": self.dept},
        )
        self.inst.user.set_password(self.pw)
        self.inst.user.must_change_password = False
        self.inst.user.save()

        self.stu1, _ = create_student_with_account(
            request=None,
            user_data={"username": "sec_stu1", "email": "s1@amu.local", "first_name": "Stu", "last_name": "One"},
            student_data={"department": self.dept, "program": self.prog, "admission_year": 2026},
        )
        self.stu1.user.set_password(self.pw)
        self.stu1.user.must_change_password = False
        self.stu1.user.save()

        self.stu2, _ = create_student_with_account(
            request=None,
            user_data={"username": "sec_stu2", "email": "s2@amu.local", "first_name": "Stu", "last_name": "Two"},
            student_data={"department": self.dept, "program": self.prog, "admission_year": 2026},
        )
        self.stu2.user.set_password(self.pw)
        self.stu2.user.must_change_password = False
        self.stu2.user.save()

        self.reg1 = CourseRegistration.objects.create(
            student=self.stu1, course_offering=self.offering, semester=self.sem, status=CourseRegistration.Status.APPROVED
        )

    def test_argon2id_password_hashing(self):
        self.assertTrue(self.admin.password.startswith("argon2$argon2id$"))

    def test_csrf_enforced_on_state_changing_endpoints(self):
        csrf_client = Client(enforce_csrf_checks=True)
        # Anonymous login POST without CSRF token must return 403
        resp = csrf_client.post(
            reverse("accounts:login"),
            {"identifier": "sec_admin", "password": self.pw},
        )
        self.assertEqual(resp.status_code, 403)

        # Authenticated POST without CSRF token must return 403
        csrf_client.force_login(self.admin)
        setting = AcademicSetting.objects.first()
        self.assertEqual(
            csrf_client.post(reverse("administration:setting_update", args=[setting.pk]), {"setting_value": "x"}).status_code,
            403,
        )
        self.assertEqual(csrf_client.post(reverse("accounts:logout")).status_code, 403)

    def test_stored_and_reflected_xss_are_escaped(self):
        payload = "<script>window.__xss=1</script>"
        # Stored XSS via announcement
        self.client.force_login(self.admin)
        self.client.post(
            reverse("announcements:create"),
            {
                "title": payload,
                "content": f"Body {payload}",
                "target_scope": Announcement.TargetScope.ALL,
                "priority": Announcement.Priority.NORMAL,
            },
        )
        ann_page = self.client.get(reverse("announcements:list"))
        self.assertEqual(ann_page.status_code, 200)
        self.assertNotContains(ann_page, payload, html=False)
        self.assertContains(ann_page, "&lt;script&gt;window.__xss=1&lt;/script&gt;", html=False)

        # Reflected XSS via search query
        stu_search = self.client.get(reverse("students:list"), {"q": payload})
        self.assertEqual(stu_search.status_code, 200)
        self.assertNotContains(stu_search, payload, html=False)

    def test_sql_injection_payloads_handled_safely(self):
        self.client.force_login(self.admin)
        sqli = "' OR '1'='1'; DROP TABLE students; --"
        for url in (
            reverse("students:list"),
            reverse("academics:course_list"),
            reverse("accounts:user_list"),
            reverse("accounts:audit_logs"),
            reverse("registration:manage"),
        ):
            resp = self.client.get(url, {"q": sqli})
            self.assertEqual(resp.status_code, 200)
        # Database table remains completely intact
        self.assertEqual(User.objects.filter(username="sec_stu1").count(), 1)

    def test_unauthenticated_access_blocked_everywhere(self):
        protected_urls = [
            reverse("core:dashboard"),
            reverse("students:list"),
            reverse("academics:overview"),
            reverse("registration:home"),
            reverse("instructors:list"),
            reverse("grading:home"),
            reverse("attendance:home"),
            reverse("reports:home"),
            reverse("announcements:list"),
            reverse("announcements:notifications"),
            reverse("administration:settings"),
            reverse("administration:backups"),
            reverse("accounts:user_list"),
            reverse("accounts:role_list"),
            reverse("accounts:audit_logs"),
        ]
        for url in protected_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302, f"Unauthenticated user was not redirected on {url}")
            self.assertIn(reverse("accounts:login"), resp["Location"])

    def test_five_role_rbac_and_idor_matrix(self):
        # Student forbidden from staff/admin endpoints & other student's records
        self.client.force_login(self.stu1.user)
        for url in (
            reverse("accounts:user_list"),
            reverse("accounts:role_list"),
            reverse("accounts:audit_logs"),
            reverse("administration:settings"),
            reverse("administration:backups"),
            reverse("students:list"),
            reverse("students:register"),
            reverse("students:detail", args=[self.stu2.pk]),
            reverse("students:photo", args=[self.stu2.pk]),
            reverse("registration:manage"),
            reverse("grading:home"),
            reverse("reports:students"),
            reverse("reports:transcript", args=[self.stu2.pk]),
        ):
            self.assertEqual(self.client.get(url).status_code, 403, f"Student accessed {url}")

        # Instructor forbidden from admin settings, unassigned gradebook/attendance, and user management
        self.client.force_login(self.inst.user)
        for url in (
            reverse("accounts:user_list"),
            reverse("administration:settings"),
            reverse("grading:gradebook", args=[self.offering.pk]),
            reverse("attendance:offering", args=[self.offering.pk]),
            reverse("reports:students"),
        ):
            self.assertEqual(self.client.get(url).status_code, 403, f"Unassigned instructor accessed {url}")

        # Department Head cannot publish grades or alter system settings/backups/users
        self.client.force_login(self.dept_head)
        for url in (
            reverse("accounts:user_list"),
            reverse("administration:settings"),
            reverse("administration:backups"),
        ):
            self.assertEqual(self.client.get(url).status_code, 403, f"Dept head accessed {url}")
        self.assertEqual(self.client.post(reverse("grading:publish", args=[self.offering.pk])).status_code, 403)

        # Registrar cannot access Super Admin settings/backups/user mgmt/audit logs
        self.client.force_login(self.registrar)
        for url in (
            reverse("accounts:user_list"),
            reverse("accounts:role_list"),
            reverse("accounts:audit_logs"),
            reverse("administration:settings"),
            reverse("administration:backups"),
        ):
            self.assertEqual(self.client.get(url).status_code, 403, f"Registrar accessed {url}")

    def test_notification_open_redirect_blocked(self):
        notif = Notification.objects.create(
            user=self.stu1.user,
            title="Phish test",
            message="test",
            link_url="https://evil.example.com/steal",
        )
        self.client.force_login(self.stu1.user)
        resp = self.client.post(reverse("announcements:mark_read", args=[notif.pk]))
        self.assertRedirects(resp, reverse("announcements:notifications"))

    def test_cookie_and_security_headers_baseline(self):
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.assertTrue(settings.CSRF_COOKIE_HTTPONLY)
        self.assertEqual(settings.SESSION_COOKIE_SAMESITE, "Lax")
        self.assertEqual(settings.CSRF_COOKIE_SAMESITE, "Lax")

        self.client.force_login(self.stu1.user)
        resp = self.client.get(reverse("core:dashboard"))
        self.assertEqual(resp["X-Frame-Options"], "DENY")
        self.assertEqual(resp["X-Content-Type-Options"], "nosniff")
        self.assertIn("Content-Security-Policy", resp)
        self.assertIn("Permissions-Policy", resp)
        self.assertIn("Referrer-Policy", resp)

    def test_file_upload_rejects_oversized_and_bad_extension(self):
        self.client.force_login(self.registrar)
        bad_ext = SimpleUploadedFile("virus.svg", b"<svg onload=alert(1)>", content_type="image/svg+xml")
        resp = self.client.post(
            reverse("students:register"),
            {
                "username": "bad_svg",
                "email": "svg@amu.local",
                "first_name": "Bad",
                "last_name": "Svg",
                "department": self.dept.pk,
                "program": self.prog.pk,
                "admission_year": 2026,
                "current_year_level": 1,
                "photo": bad_ext,
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Only JPG, PNG, and WebP")

        big_bytes = BytesIO()
        Image.new("RGB", (50, 50), color="red").save(big_bytes, format="PNG")
        padded = big_bytes.getvalue() + (b"\x00" * (settings.MAX_PHOTO_UPLOAD_BYTES + 1024))
        big_file = SimpleUploadedFile("huge.png", padded, content_type="image/png")
        resp2 = self.client.post(
            reverse("students:register"),
            {
                "username": "big_png",
                "email": "big@amu.local",
                "first_name": "Big",
                "last_name": "Png",
                "department": self.dept.pk,
                "program": self.prog.pk,
                "admission_year": 2026,
                "current_year_level": 1,
                "photo": big_file,
            },
        )
        self.assertEqual(resp2.status_code, 200)
        self.assertContains(resp2, "smaller than")

    def test_excel_formula_injection_neutralized(self):
        for payload in ("=1+1", "+cmd|' /C calc'!A0", "-2+3", "@SUM(A1:A2)"):
            self.assertTrue(_sanitize_excel_cell(payload).startswith("'"))
        self.assertEqual(_sanitize_excel_cell("Normal Value"), "Normal Value")
