"""Identity, RBAC, session tracking, password reset, and append-only audit models."""
import uuid

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.core.models import TimeStampedModel


def user_avatar_upload_path(instance, filename: str) -> str:
    """Generate a non-guessable UUID path for private user profile pictures."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
    if ext not in {"jpg", "jpeg", "png", "webp"}:
        ext = "jpg"
    return f"users/avatars/{uuid.uuid4().hex}.{ext}"


class User(AbstractUser):
    """Custom university user account extending Django's AbstractUser."""

    email = models.EmailField(unique=True)
    middle_name = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    avatar = models.ImageField(
        upload_to=user_avatar_upload_path, null=True, blank=True
    )
    must_change_password = models.BooleanField(default=False)
    failed_login_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "users"
        ordering = ["username"]
        verbose_name = "User"
        verbose_name_plural = "Users"

    @property
    def full_display_name(self) -> str:
        parts = [self.first_name, self.middle_name, self.last_name]
        name = " ".join(p.strip() for p in parts if p and p.strip())
        return name or self.username

    @property
    def initials(self) -> str:
        first = (self.first_name or self.username or "U")[:1].upper()
        last = (self.last_name or (self.username[1:2] if len(self.username) > 1 else ""))[:1].upper()
        return f"{first}{last}"

    @property
    def has_display_photo(self) -> bool:
        if self.avatar:
            return True
        stu = getattr(self, "student_profile", None)
        return bool(stu and stu.photo)

    @property
    def is_locked(self) -> bool:
        return bool(self.locked_until and self.locked_until > timezone.now())

    def get_role_codes(self) -> set[str]:
        if not self.pk:
            return set()
        return set(self.user_roles.values_list("role__code", flat=True))

    @property
    def primary_role(self):
        if not self.pk:
            return None
        assignment = self.user_roles.select_related("role").order_by("assigned_at").first()
        if assignment:
            return assignment.role
        if self.is_superuser:
            return Role.objects.filter(code="super_admin").first()
        return None

    def has_role(self, *role_codes: str) -> bool:
        if not self.is_authenticated or not self.is_active:
            return False
        if self.is_superuser and "super_admin" in role_codes:
            return True
        return bool(self.get_role_codes().intersection(role_codes))

    def has_perm_code(self, perm_code: str) -> bool:
        """Check fine-grained RBAC permission code against assigned roles."""
        if not self.is_authenticated or not self.is_active:
            return False
        if self.is_superuser:
            return True
        return RolePermission.objects.filter(
            role__user_assignments__user=self,
            permission__code=perm_code,
        ).exists()

    def get_permission_codes(self) -> set[str]:
        if not self.is_authenticated or not self.is_active:
            return set()
        if self.is_superuser:
            return set(Permission.objects.values_list("code", flat=True))
        return set(
            RolePermission.objects.filter(role__user_assignments__user=self).values_list(
                "permission__code", flat=True
            )
        )

    def __str__(self) -> str:
        return f"{self.username} ({self.full_display_name})"


class Role(TimeStampedModel):
    """System or custom role (supports multi-role assignment per user)."""

    code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    is_system_role = models.BooleanField(default=False)

    class Meta:
        db_table = "roles"
        ordering = ["name"]
        verbose_name = "Role"
        verbose_name_plural = "Roles"

    def __str__(self) -> str:
        return self.name


class Permission(TimeStampedModel):
    """Granular application permission code mapped to modules."""

    code = models.CharField(max_length=100, unique=True)
    module = models.CharField(max_length=50, db_index=True)
    description = models.CharField(max_length=255)

    class Meta:
        db_table = "permissions"
        ordering = ["module", "code"]
        verbose_name = "Permission"
        verbose_name_plural = "Permissions"

    def __str__(self) -> str:
        return f"{self.code} ({self.module})"


class RolePermission(models.Model):
    """Many-to-many join between Role and Permission."""

    role = models.ForeignKey(
        Role, on_delete=models.CASCADE, related_name="role_permissions"
    )
    permission = models.ForeignKey(
        Permission, on_delete=models.CASCADE, related_name="role_permissions"
    )
    granted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "role_permissions"
        constraints = [
            models.UniqueConstraint(
                fields=["role", "permission"], name="uq_role_permission"
            )
        ]

    def __str__(self) -> str:
        return f"{self.role.code} -> {self.permission.code}"


class UserRole(models.Model):
    """Scoped role assignment allowing dual roles (e.g. Dept Head + Instructor)."""

    class ScopeType(models.TextChoices):
        GLOBAL = "global", "University-wide"
        COLLEGE = "college", "College"
        DEPARTMENT = "department", "Department"
        PROGRAM = "program", "Program"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="user_roles",
    )
    role = models.ForeignKey(
        Role, on_delete=models.RESTRICT, related_name="user_assignments"
    )
    scope_type = models.CharField(
        max_length=20, choices=ScopeType.choices, default=ScopeType.GLOBAL
    )
    scope_id = models.PositiveBigIntegerField(null=True, blank=True)
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="role_assignments_made",
    )
    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "user_roles"
        ordering = ["user__username", "role__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "role", "scope_type", "scope_id"],
                name="uq_user_role_scope",
            ),
            models.UniqueConstraint(
                fields=["user", "role", "scope_type"],
                condition=models.Q(scope_id__isnull=True),
                name="uq_user_role_global_scope",
            ),
        ]

    def __str__(self) -> str:
        scope = (
            f"{self.scope_type}:{self.scope_id}"
            if self.scope_id
            else self.scope_type
        )
        return f"{self.user.username} - {self.role.code} ({scope})"


class PasswordResetToken(models.Model):
    """Single-use password reset token stored strictly as a SHA-256 hash."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="password_reset_tokens",
    )
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "password_reset_tokens"
        ordering = ["-created_at"]

    @property
    def is_valid(self) -> bool:
        return self.used_at is None and self.expires_at > timezone.now()

    def __str__(self) -> str:
        status = "used" if self.used_at else ("active" if self.is_valid else "expired")
        return f"ResetToken({self.user.username}, {status})"


class UserSession(models.Model):
    """Tracked login session enabling server-side revocation and audit visibility."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="tracked_sessions",
    )
    session_key_hash = models.CharField(max_length=64, unique=True, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_active_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "user_sessions"
        ordering = ["-last_active_at"]

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None and self.expires_at > timezone.now()

    def __str__(self) -> str:
        return f"Session({self.user.username}, active={self.is_active})"


class AuditLog(models.Model):
    """Append-only security & activity audit trail."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=100, db_index=True)
    entity_type = models.CharField(max_length=100, blank=True, db_index=True)
    entity_id = models.CharField(max_length=100, blank=True)
    description = models.TextField(blank=True)
    old_values = models.JSONField(null=True, blank=True)
    new_values = models.JSONField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "audit_logs"
        ordering = ["-created_at"]
        verbose_name = "Audit Log"
        verbose_name_plural = "Audit Logs"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError("Audit logs are append-only and cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Audit logs are append-only and cannot be deleted.")

    def __str__(self) -> str:
        actor = self.user.username if self.user else "anonymous"
        return f"[{self.created_at:%Y-%m-%d %H:%M}] {actor}: {self.action}"
