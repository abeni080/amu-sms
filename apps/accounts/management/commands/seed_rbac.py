"""Idempotent RBAC, default security settings, and optional DEMO user seeder."""
import secrets

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import Permission, Role, RolePermission, User, UserRole
from apps.core.models import AcademicSetting


SYSTEM_ROLES = [
    ("super_admin", "Super Administrator", "Full university platform administration and security controls."),
    ("registrar", "Registrar", "Manages student/instructor records, academic structure, approvals, and grade publishing."),
    ("department_head", "Department Head", "Oversees department offerings, teaching assignments, registration and grade reviews."),
    ("instructor", "Instructor / Lecturer", "Manages assigned courses, assessments, marks, and attendance."),
    ("student", "Student", "Accesses personal dashboard, course registration, results, attendance, and unofficial transcript."),
]

PERMISSION_CATALOG = [
    # Administration & Security
    ("users.manage", "accounts", "Create, update, activate/deactivate users and manage sessions"),
    ("roles.manage", "accounts", "View and configure role permission matrices"),
    ("audit.view", "accounts", "Inspect append-only security and activity logs"),
    ("settings.manage", "administration", "Manage configurable system and academic settings"),
    ("backups.manage", "administration", "Trigger and review database backup operations"),
    # Students
    ("students.view", "students", "View student directory and profiles"),
    ("students.manage", "students", "Register, edit, archive, and update academic status of students"),
    # Academic Structure
    ("academics.view", "academics", "View colleges, departments, programs, semesters, and courses"),
    ("academics.manage", "academics", "Manage colleges, departments, programs, years, semesters, courses, and offerings"),
    # Registration
    ("registration.self", "registration", "Browse offerings and submit own course registrations"),
    ("registration.approve", "registration", "Approve, reject, or override course registrations"),
    # Instructors
    ("instructors.view", "instructors", "View instructor profiles and assignments"),
    ("instructors.manage", "instructors", "Register instructors and assign them to course offerings"),
    # Grading
    ("grading.enter", "grading", "Configure assessments and enter student marks for assigned offerings"),
    ("grading.approve", "grading", "Review and approve submitted course grades"),
    ("grading.publish", "grading", "Publish approved grades and authorize post-publish modifications"),
    ("grading.view_own", "grading", "View own published grades, GPA, and CGPA"),
    # Attendance
    ("attendance.record", "attendance", "Record and update attendance for assigned offerings"),
    ("attendance.view", "attendance", "View attendance reports"),
    ("attendance.view_own", "attendance", "View own attendance records"),
    # Reports
    ("reports.generate", "reports", "Generate institutional PDF/Excel reports and official transcripts"),
    ("reports.own_transcript", "reports", "View/export own unofficial academic transcript"),
    # Announcements
    ("announcements.publish", "announcements", "Publish announcements and send targeted notifications"),
    ("announcements.view", "announcements", "Read published announcements and own notifications"),
]

ROLE_PERMISSIONS_MAP = {
    "super_admin": [code for code, _, _ in PERMISSION_CATALOG],
    "registrar": [
        "students.view", "students.manage",
        "academics.view", "academics.manage",
        "registration.approve",
        "instructors.view", "instructors.manage",
        "grading.approve", "grading.publish",
        "attendance.view",
        "reports.generate",
        "announcements.publish", "announcements.view",
    ],
    "department_head": [
        "students.view",
        "academics.view",
        "registration.approve",
        "instructors.view", "instructors.manage",
        "grading.approve",
        "attendance.view",
        "reports.generate",
        "announcements.publish", "announcements.view",
    ],
    "instructor": [
        "students.view",
        "academics.view",
        "grading.enter",
        "attendance.record", "attendance.view",
        "announcements.publish", "announcements.view",
    ],
    "student": [
        "academics.view",
        "registration.self",
        "grading.view_own",
        "attendance.view_own",
        "reports.own_transcript",
        "announcements.view",
    ],
}

DEFAULT_SETTINGS = [
    ("institution_name", "Arba Minch University", "string", "branding", "Official institution name shown across UI and reports."),
    ("system_title", "AMU Student Management System", "string", "branding", "System display title."),
    ("active_academic_period_label", "2026/27 - Sem I (Demo)", "string", "academics", "Current academic period label shown in topbar."),
    ("max_failed_login_attempts", "5", "integer", "security", "Failed logins before temporary account lockout."),
    ("lockout_minutes", "15", "integer", "security", "Duration in minutes for temporary account lockout."),
    ("password_reset_expiry_hours", "1", "integer", "security", "Validity window in hours for password reset tokens."),
]


class Command(BaseCommand):
    help = "Seed system roles, RBAC permissions, default security settings, and optional demo users."

    def add_arguments(self, parser):
        parser.add_argument(
            "--with-demo-users",
            action="store_true",
            help="Create clearly labeled DEMO users (one per role) with generated passwords.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        # 1. Roles
        role_objs = {}
        for code, name, desc in SYSTEM_ROLES:
            role, _ = Role.objects.get_or_create(
                code=code,
                defaults={"name": name, "description": desc, "is_system_role": True},
            )
            role_objs[code] = role

        # 2. Permissions
        perm_objs = {}
        for code, module, desc in PERMISSION_CATALOG:
            perm, _ = Permission.objects.get_or_create(
                code=code,
                defaults={"module": module, "description": desc},
            )
            perm_objs[code] = perm

        # 3. Role-Permission mappings
        for role_code, perm_codes in ROLE_PERMISSIONS_MAP.items():
            role = role_objs[role_code]
            for perm_code in perm_codes:
                RolePermission.objects.get_or_create(role=role, permission=perm_objs[perm_code])

        # 4. Default configurable settings (marked as demo defaults)
        for key, value, vtype, category, desc in DEFAULT_SETTINGS:
            AcademicSetting.objects.get_or_create(
                setting_key=key,
                defaults={
                    "setting_value": value,
                    "value_type": vtype,
                    "category": category,
                    "description": desc,
                    "is_demo_default": True,
                },
            )

        # 5. Ensure existing Django superusers carry the super_admin role
        sa_role = role_objs["super_admin"]
        for superuser in User.objects.filter(is_superuser=True):
            UserRole.objects.get_or_create(
                user=superuser,
                role=sa_role,
                scope_type=UserRole.ScopeType.GLOBAL,
                scope_id=None,
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(role_objs)} roles, {len(perm_objs)} permissions, and default settings."
            )
        )

        # 6. Optional DEMO users for local role testing
        if options["with_demo_users"]:
            demo_specs = [
                ("demo_registrar", "demo.registrar@amu-sms.local", "Selam", "Bekele", "registrar"),
                ("demo_depthead", "demo.depthead@amu-sms.local", "Dawit", "Tadesse", "department_head"),
                ("demo_instructor", "demo.instructor@amu-sms.local", "Hanna", "Girma", "instructor"),
                ("demo_student", "demo.student@amu-sms.local", "Abebe", "Kebede", "student"),
            ]
            self.stdout.write(self.style.WARNING("\nDEMO ACCOUNTS (for local testing only):"))
            for username, email, fname, lname, role_code in demo_specs:
                user = User.objects.filter(username=username).first()
                if user:
                    self.stdout.write(f"  - {username} ({role_code}): already exists (skipped)")
                    continue
                password = f"Demo-{secrets.token_urlsafe(9)}!"
                user = User.objects.create_user(
                    username=username,
                    email=email,
                    password=password,
                    first_name=fname,
                    last_name=lname,
                    must_change_password=False,
                )
                UserRole.objects.create(
                    user=user,
                    role=role_objs[role_code],
                    scope_type=UserRole.ScopeType.GLOBAL,
                )
                self.stdout.write(f"  - {username} ({role_code}) | password: {password}")
