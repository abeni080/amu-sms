"""Phase 5 student management, ID generation, secure photo upload, and authorization tests."""
from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from apps.academics.models import College, Department, Program
from apps.accounts.models import Role, User, UserRole
from apps.students.models import Student, StudentStatusHistory
from apps.students.services import create_student_with_account, generate_student_id


def _make_png_upload(name: str = "passport.png") -> SimpleUploadedFile:
    buf = BytesIO()
    img = Image.new("RGB", (200, 200), color=(19, 64, 116))
    img.save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


class StudentManagementTests(TestCase):
    def setUp(self):
        call_command("seed_rbac", verbosity=0)
        self.college = College.objects.create(code="T-COL", name="Test College")
        self.dept_cs = Department.objects.create(college=self.college, code="CS", name="Computer Science")
        self.dept_it = Department.objects.create(college=self.college, code="IT", name="Information Tech")
        self.prog_cs = Program.objects.create(department=self.dept_cs, code="BSC-CS", name="BSc CS")
        self.prog_it = Program.objects.create(department=self.dept_it, code="BSC-IT", name="BSc IT")

        self.registrar = User.objects.create_user(
            username="reg_test", email="reg@amu-sms.local", password="StrongRegistrarPassword!1"
        )
        UserRole.objects.create(user=self.registrar, role=Role.objects.get(code="registrar"))

        self.student_a, _ = create_student_with_account(
            request=None,
            user_data={"username": "stu_a", "email": "stua@amu-sms.local", "first_name": "Abel", "last_name": "Bekele"},
            student_data={"department": self.dept_cs, "program": self.prog_cs, "admission_year": 2026},
            photo_file=_make_png_upload("a.png"),
        )
        self.student_b, _ = create_student_with_account(
            request=None,
            user_data={"username": "stu_b", "email": "stub@amu-sms.local", "first_name": "Sara", "last_name": "Desta"},
            student_data={"department": self.dept_it, "program": self.prog_it, "admission_year": 2026},
            photo_file=_make_png_upload("b.png"),
        )

    def test_atomic_student_id_generation(self):
        id1 = generate_student_id("MATH", 2026)
        id2 = generate_student_id("MATH", 2026)
        self.assertEqual(id1, "AMU/MATH/0001/26")
        self.assertEqual(id2, "AMU/MATH/0002/26")

    def test_registration_view_persists_student_and_validates_photo(self):
        self.client.force_login(self.registrar)

        # Reject disguised HTML pretending to be a JPEG
        fake_img = SimpleUploadedFile("shell.jpg", b"<script>alert(1)</script>", content_type="image/jpeg")
        resp_bad = self.client.post(
            reverse("students:register"),
            {
                "username": "fake_photo_stu",
                "email": "fake@amu-sms.local",
                "first_name": "Bad",
                "last_name": "Photo",
                "department": self.dept_cs.pk,
                "program": self.prog_cs.pk,
                "admission_year": 2026,
                "current_year_level": 1,
                "photo": fake_img,
            },
        )
        self.assertEqual(resp_bad.status_code, 200)
        self.assertFalse(Student.objects.filter(user__username="fake_photo_stu").exists())

        # Valid registration succeeds
        resp_ok = self.client.post(
            reverse("students:register"),
            {
                "username": "real_stu",
                "email": "real@amu-sms.local",
                "first_name": "Meron",
                "last_name": "Tadesse",
                "department": self.dept_cs.pk,
                "program": self.prog_cs.pk,
                "admission_year": 2026,
                "current_year_level": 1,
                "photo": _make_png_upload("real.png"),
            },
        )
        created = Student.objects.get(user__username="real_stu")
        self.assertRedirects(resp_ok, reverse("students:detail", args=[created.pk]))
        self.assertTrue(created.photo)
        self.assertTrue(created.user.has_role("student"))

    def test_rejects_mismatched_department_and_program(self):
        self.client.force_login(self.registrar)
        resp = self.client.post(
            reverse("students:register"),
            {
                "username": "mismatch_stu",
                "email": "mismatch@amu-sms.local",
                "first_name": "Mis",
                "last_name": "Match",
                "department": self.dept_cs.pk,
                "program": self.prog_it.pk,
                "admission_year": 2026,
                "current_year_level": 1,
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "does not belong to the chosen department")

    def test_student_rbac_and_photo_object_level_auth(self):
        # Newly created student is forced to change temporary password first
        self.client.force_login(self.student_a.user)
        self.assertRedirects(
            self.client.get(reverse("students:detail", args=[self.student_a.pk])),
            reverse("accounts:change_password"),
        )

        # Once password is changed, RBAC & object-level authorization apply
        self.student_a.user.must_change_password = False
        self.student_a.user.save(update_fields=["must_change_password"])
        self.client.force_login(self.student_a.user)

        # Student cannot view directory, register, or view another student's profile/photo
        self.assertEqual(self.client.get(reverse("students:list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("students:register")).status_code, 403)
        self.assertEqual(self.client.get(reverse("students:detail", args=[self.student_b.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("students:photo", args=[self.student_b.pk])).status_code, 403)

        # Student CAN view own profile and own photo
        self.assertEqual(self.client.get(reverse("students:detail", args=[self.student_a.pk])).status_code, 200)
        own_photo = self.client.get(reverse("students:photo", args=[self.student_a.pk]))
        self.assertEqual(own_photo.status_code, 200)
        self.assertEqual(own_photo["X-Content-Type-Options"], "nosniff")
        own_photo.close()

    def test_status_history_is_append_only_and_archive_restore_works(self):
        self.client.force_login(self.registrar)
        self.client.post(
            reverse("students:status_change", args=[self.student_a.pk]),
            {"new_status": Student.AcademicStatus.PROBATION, "reason": "Term GPA below demo threshold"},
        )
        self.student_a.refresh_from_db()
        self.assertEqual(self.student_a.academic_status, Student.AcademicStatus.PROBATION)

        hist = StudentStatusHistory.objects.filter(student=self.student_a).first()
        hist.reason = "tampered"
        with self.assertRaises(ValidationError):
            hist.save()
        with self.assertRaises(ValidationError):
            hist.delete()

        # Soft-delete archive & restore
        self.client.post(reverse("students:archive", args=[self.student_a.pk]))
        self.student_a.refresh_from_db()
        self.assertIsNotNone(self.student_a.deleted_at)
        self.client.post(reverse("students:restore", args=[self.student_a.pk]))
        self.student_a.refresh_from_db()
        self.assertIsNone(self.student_a.deleted_at)

    def test_ajax_programs_filters_by_department(self):
        self.client.force_login(self.registrar)
        resp = self.client.get(reverse("students:ajax_programs"), {"department_id": self.dept_cs.pk})
        self.assertEqual(resp.status_code, 200)
        names = [p["name"] for p in resp.json()["programs"]]
        self.assertEqual(names, ["BSc CS"])
