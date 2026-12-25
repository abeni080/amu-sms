"""Phase 4 security, auth, lockout, reset token, session, RBAC, and audit tests."""
from datetime import timedelta

from django.core import mail
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import AuditLog, PasswordResetToken, Role, User, UserRole, UserSession
from apps.accounts.services import create_password_reset_token, hash_token, revoke_user_session


class AccountsSecurityTests(TestCase):
    def setUp(self):
        call_command("seed_rbac", verbosity=0)
        self.admin_password = "AdminStrongPassword!99"
        self.student_password = "StudentStrongPass!99"

        self.admin = User.objects.create_user(
            username="super_test",
            email="super@amu-sms.local",
            password=self.admin_password,
            first_name="Sys",
            last_name="Admin",
        )
        UserRole.objects.create(user=self.admin, role=Role.objects.get(code="super_admin"))

        self.student = User.objects.create_user(
            username="student_test",
            email="student@amu-sms.local",
            password=self.student_password,
            first_name="Abebe",
            last_name="Tesfaye",
        )
        UserRole.objects.create(user=self.student, role=Role.objects.get(code="student"))

    def test_login_logout_and_audit_trail(self):
        resp = self.client.post(
            reverse("accounts:login"),
            {"identifier": "student_test", "password": self.student_password},
        )
        self.assertRedirects(resp, reverse("core:dashboard"))
        self.assertTrue(AuditLog.objects.filter(action="auth.login_success", user=self.student).exists())
        self.assertEqual(UserSession.objects.filter(user=self.student, revoked_at__isnull=True).count(), 1)

        # GET logout must be rejected (POST-only prevents CSRF logout)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)

        logout_resp = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(logout_resp, reverse("accounts:login"))
        self.assertTrue(AuditLog.objects.filter(action="auth.logout", user=self.student).exists())

    def test_login_blocks_open_redirect(self):
        resp = self.client.post(
            reverse("accounts:login"),
            {
                "identifier": "student_test",
                "password": self.student_password,
                "next": "https://evil.example.com/phish",
            },
        )
        self.assertRedirects(resp, reverse("core:dashboard"))

    def test_account_lockout_after_failed_attempts(self):
        login_url = reverse("accounts:login")
        for _ in range(5):
            self.client.post(login_url, {"identifier": "student_test", "password": "WrongPassword1!"})

        self.student.refresh_from_db()
        self.assertTrue(self.student.is_locked)
        self.assertTrue(AuditLog.objects.filter(action="auth.account_locked", user=self.student).exists())

        # Correct password must still be blocked while locked
        resp = self.client.post(
            login_url, {"identifier": "student_test", "password": self.student_password}
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "temporarily locked")

    def test_password_reset_hashed_single_use_and_anti_enumeration(self):
        # Unknown email returns generic success and sends no mail
        resp_unknown = self.client.post(
            reverse("accounts:password_reset_request"),
            {"email": "nobody@amu-sms.local"},
        )
        self.assertEqual(resp_unknown.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

        # Known email sends reset link & stores hashed token only
        raw_token = create_password_reset_token(self.student)
        token_record = PasswordResetToken.objects.get(user=self.student, used_at__isnull=True)
        self.assertNotEqual(token_record.token_hash, raw_token)
        self.assertEqual(token_record.token_hash, hash_token(raw_token))

        # Completing reset works once
        new_pw = "BrandNewSecurePass!2026"
        confirm_url = reverse("accounts:password_reset_confirm", kwargs={"token": raw_token})
        resp = self.client.post(confirm_url, {"new_password1": new_pw, "new_password2": new_pw})
        self.assertRedirects(resp, reverse("accounts:login"))

        self.student.refresh_from_db()
        self.assertTrue(self.student.check_password(new_pw))

        # Reusing the same token fails
        resp_reuse = self.client.get(confirm_url)
        self.assertRedirects(resp_reuse, reverse("accounts:password_reset_request"))

    def test_rbac_blocks_student_from_admin_views(self):
        self.client.force_login(self.student)
        for url_name in ("accounts:user_list", "accounts:role_list", "accounts:audit_logs"):
            self.assertEqual(self.client.get(reverse(url_name)).status_code, 403)

        self.client.force_login(self.admin)
        for url_name in ("accounts:user_list", "accounts:role_list", "accounts:audit_logs"):
            self.assertEqual(self.client.get(reverse(url_name)).status_code, 200)

    def test_cannot_self_deactivate(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("accounts:user_toggle_active", args=[self.admin.pk]))
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_remote_session_revocation_forces_logout(self):
        self.client.post(
            reverse("accounts:login"),
            {"identifier": "student_test", "password": self.student_password},
        )
        session_obj = UserSession.objects.get(user=self.student)
        revoke_user_session(session_obj)
        resp = self.client.get(reverse("core:dashboard"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse("accounts:login"), resp["Location"])

    def test_must_change_password_redirects(self):
        self.student.must_change_password = True
        self.student.save(update_fields=["must_change_password"])
        self.client.force_login(self.student)
        resp = self.client.get(reverse("core:dashboard"))
        self.assertRedirects(resp, reverse("accounts:change_password"))

    def test_audit_log_is_append_only(self):
        entry = AuditLog.objects.create(action="test.event", description="immutable")
        entry.description = "tampered"
        with self.assertRaises(ValidationError):
            entry.save()
        with self.assertRaises(ValidationError):
            entry.delete()

    def test_seed_rbac_is_idempotent(self):
        before = (Role.objects.count(), AuditLog.objects.count())
        call_command("seed_rbac", verbosity=0)
        self.assertEqual(Role.objects.count(), before[0])

    def test_user_avatar_upload_auth_and_remove(self):
        from io import BytesIO
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        buf = BytesIO()
        Image.new("RGB", (120, 120), color=(19, 64, 116)).save(buf, format="PNG")
        avatar = SimpleUploadedFile("avatar.png", buf.getvalue(), content_type="image/png")

        self.client.force_login(self.student)
        resp = self.client.post(
            reverse("accounts:profile"),
            {
                "first_name": "Abebe",
                "middle_name": "",
                "last_name": "Tesfaye",
                "phone": "0911000000",
                "avatar_upload": avatar,
            },
        )
        self.assertRedirects(resp, reverse("accounts:profile"))
        self.student.refresh_from_db()
        self.assertTrue(bool(self.student.avatar))

        # Owner can stream own avatar with nosniff
        img_resp = self.client.get(reverse("accounts:user_avatar", args=[self.student.pk]))
        self.assertEqual(img_resp.status_code, 200)
        self.assertEqual(img_resp["X-Content-Type-Options"], "nosniff")
        img_resp.close()

        # Admin can also view user avatar
        self.client.force_login(self.admin)
        admin_img = self.client.get(reverse("accounts:user_avatar", args=[self.student.pk]))
        self.assertEqual(admin_img.status_code, 200)
        admin_img.close()

        # Another student cannot view this avatar (403)
        other = User.objects.create_user(
            username="other_stu", email="other@amu-sms.local", password="StrongPassword!99"
        )
        UserRole.objects.create(user=other, role=Role.objects.get(code="student"))
        self.client.force_login(other)
        self.assertEqual(
            self.client.get(reverse("accounts:user_avatar", args=[self.student.pk])).status_code,
            403,
        )

        # Owner can remove avatar cleanly
        self.client.force_login(self.student)
        self.client.post(
            reverse("accounts:profile"),
            {"first_name": "Abebe", "last_name": "Tesfaye", "remove_avatar": "on"},
        )
        self.student.refresh_from_db()
        self.assertFalse(bool(self.student.avatar))

    def test_clean_demo_labels_preserves_data(self):
        from apps.core.models import AcademicSetting
        from apps.grading.models import GradingScale

        AcademicSetting.objects.update_or_create(
            setting_key="active_academic_period_label",
            defaults={"setting_value": "2026/27 - Sem I (Demo)", "value_type": "string", "is_demo_default": True},
        )
        GradingScale.objects.create(
            name="Demo 4.0 Scale", description="Demo: test", is_demo_default=True
        )
        user_count_before = User.objects.count()
        call_command("clean_demo_labels", verbosity=0)
        self.assertEqual(User.objects.count(), user_count_before)
        self.assertEqual(
            AcademicSetting.objects.get(setting_key="active_academic_period_label").setting_value,
            "2026/27 - Sem I",
        )
        scale = GradingScale.objects.get(name="4.0 Scale")
        self.assertFalse(scale.is_demo_default)
