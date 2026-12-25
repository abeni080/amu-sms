"""Core architecture & security baseline tests."""
from decimal import Decimal

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.core.models import AcademicSetting
from apps.core.services import get_setting, next_sequence_value


class CoreArchitectureTests(TestCase):
    def setUp(self):
        call_command("seed_rbac", verbosity=0)
        self.user = User.objects.create_superuser(
            username="admin_core",
            email="admin_core@amu-sms.local",
            password="VeryStrongPassword!2026",
        )

    def test_dashboard_requires_login_and_redirects(self):
        response = self.client.get(reverse("core:dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response["Location"])

    def test_authenticated_dashboard_has_security_headers(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("core:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "AMU Student Management System")
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertIn("Content-Security-Policy", response)
        self.assertIn("Referrer-Policy", response)

    def test_health_endpoint_is_public_and_reports_ok(self):
        response = self.client.get(reverse("core:health_check"))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["status"], "ok")
        self.assertTrue(payload["database"]["connected"])

    def test_typed_academic_settings_lookup(self):
        AcademicSetting.objects.create(
            setting_key="demo_max_credits",
            setting_value="21",
            value_type=AcademicSetting.ValueType.INTEGER,
            category="registration",
        )
        AcademicSetting.objects.create(
            setting_key="demo_probation_cgpa",
            setting_value="2.00",
            value_type=AcademicSetting.ValueType.DECIMAL,
            category="grading",
        )
        self.assertEqual(get_setting("demo_max_credits"), 21)
        self.assertEqual(get_setting("demo_probation_cgpa"), Decimal("2.00"))
        self.assertEqual(get_setting("nonexistent_key", "fallback"), "fallback")

    def test_atomic_id_sequence_increments(self):
        first = next_sequence_value("student_2026_cs")
        second = next_sequence_value("student_2026_cs")
        other = next_sequence_value("student_2026_it")
        self.assertEqual((first, second, other), (1, 2, 1))
