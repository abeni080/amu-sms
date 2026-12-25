"""Student registration, atomic ID generation, photo sanitization, and status services."""
from io import BytesIO
import secrets
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image, ImageOps, UnidentifiedImageError

from apps.accounts.models import Role, User, UserRole
from apps.accounts.services import log_audit_event
from apps.core.services import get_setting, next_sequence_value

from .models import Student, StudentStatusHistory

ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
ALLOWED_PIL_FORMATS = {
    "JPEG": ("jpg", "image/jpeg"),
    "PNG": ("png", "image/png"),
    "WEBP": ("webp", "image/webp"),
}


def generate_student_id(department_code: str, admission_year: int) -> str:
    """Atomically generate a unique Student ID using configurable template.

    Default template is clearly labeled as a demonstration format until official
    AMU Student ID formatting rules are provided.
    """
    dept = department_code.upper().replace(" ", "")
    yy = str(admission_year)[-2:]
    seq_key = f"student_{admission_year}_{dept}"
    seq_num = next_sequence_value(seq_key)

    template = get_setting("student_id_template", "AMU/{DEPT}/{SEQ:04d}/{YY}")
    try:
        return template.format(DEPT=dept, SEQ=seq_num, YEAR=admission_year, YY=yy)
    except (KeyError, ValueError):
        return f"AMU/{dept}/{seq_num:04d}/{yy}"


def validate_and_sanitize_photo(uploaded_file) -> ContentFile:
    """Verify uploaded file is a genuine image, strip metadata, and re-encode safely."""
    if uploaded_file.size > settings.MAX_PHOTO_UPLOAD_BYTES:
        max_mb = settings.MAX_PHOTO_UPLOAD_BYTES // (1024 * 1024)
        raise ValidationError(f"Photograph must be smaller than {max_mb} MB.")

    ext = (
        uploaded_file.name.rsplit(".", 1)[-1].lower()
        if "." in uploaded_file.name
        else ""
    )
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError("Only JPG, PNG, and WebP photographs are allowed.")

    try:
        raw_bytes = uploaded_file.read()
        img = Image.open(BytesIO(raw_bytes))
        pil_format = img.format
        if pil_format not in ALLOWED_PIL_FORMATS:
            raise ValidationError("Unsupported or invalid image format.")
        img.verify()

        # Re-open after verify() to transpose orientation and strip EXIF metadata
        img = Image.open(BytesIO(raw_bytes))
        img = ImageOps.exif_transpose(img)
        if pil_format == "JPEG" and img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        # Constrain huge images cleanly to passport-friendly dimensions
        img.thumbnail((800, 800), Image.Resampling.LANCZOS)

        out = BytesIO()
        save_kwargs = {"quality": 88} if pil_format in ("JPEG", "WEBP") else {}
        img.save(out, format=pil_format, **save_kwargs)
        clean_ext, _ = ALLOWED_PIL_FORMATS[pil_format]
        return ContentFile(out.getvalue(), name=f"{uuid.uuid4().hex}.{clean_ext}")
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise ValidationError("Uploaded file is not a valid image.") from exc


def generate_initial_password() -> str:
    return f"Amu-{secrets.token_urlsafe(8)}!"


def student_photo_access_allowed(user: User, student: Student) -> bool:
    """Object-level authorization for viewing private student photographs."""
    if not user.is_authenticated or not user.is_active:
        return False
    if student.user_id == user.pk:
        return True
    return user.has_perm_code("students.view") or user.has_perm_code("students.manage")


@transaction.atomic
def create_student_with_account(
    *,
    request,
    user_data: dict,
    student_data: dict,
    photo_file=None,
    initial_password: str = "",
) -> tuple[Student, str]:
    """Create User (student role), unique Student ID, Student profile, and audit trail."""
    temp_password = initial_password or generate_initial_password()
    student_role, _ = Role.objects.get_or_create(
        code="student",
        defaults={"name": "Student", "is_system_role": True},
    )

    user = User(
        username=user_data["username"].strip(),
        email=user_data["email"].strip(),
        first_name=user_data["first_name"].strip(),
        middle_name=user_data.get("middle_name", "").strip(),
        last_name=user_data["last_name"].strip(),
        phone=user_data.get("phone", "").strip(),
        must_change_password=True,
        is_active=True,
    )
    user.set_password(temp_password)
    user.save()

    UserRole.objects.create(
        user=user,
        role=student_role,
        scope_type=UserRole.ScopeType.GLOBAL,
        assigned_by=request.user if request and request.user.is_authenticated else None,
    )

    department = student_data["department"]
    admission_year = student_data["admission_year"]
    student_id_number = generate_student_id(department.code, admission_year)

    student = Student(
        user=user,
        student_id_number=student_id_number,
        department=department,
        program=student_data["program"],
        admission_year=admission_year,
        entry_semester=student_data.get("entry_semester"),
        current_year_level=student_data.get("current_year_level", 1),
        academic_status=Student.AcademicStatus.ACTIVE,
        gender=student_data.get("gender", ""),
        date_of_birth=student_data.get("date_of_birth"),
        nationality=student_data.get("nationality", "Ethiopian"),
        region=student_data.get("region", ""),
        address=student_data.get("address", ""),
        emergency_contact_name=student_data.get("emergency_contact_name", ""),
        emergency_contact_phone=student_data.get("emergency_contact_phone", ""),
        emergency_contact_relation=student_data.get("emergency_contact_relation", ""),
    )
    if photo_file:
        student.photo = validate_and_sanitize_photo(photo_file)

    student.full_clean()
    student.save()

    StudentStatusHistory.objects.create(
        student=student,
        previous_status="",
        new_status=Student.AcademicStatus.ACTIVE,
        semester=student.entry_semester,
        reason="Initial student registration.",
        changed_by=request.user if request and request.user.is_authenticated else None,
    )

    log_audit_event(
        action="students.registered",
        user=request.user if request and request.user.is_authenticated else None,
        request=request,
        entity_type="Student",
        entity_id=student.pk,
        description=f"Registered student {student.student_id_number} ({user.full_display_name}).",
        new_values={
            "student_id_number": student.student_id_number,
            "department": department.code,
            "program": student.program.code,
            "admission_year": admission_year,
        },
    )
    return student, temp_password


@transaction.atomic
def change_student_status(
    *, request, student: Student, new_status: str, reason: str, semester=None
) -> StudentStatusHistory:
    """Update student academic status and write immutable history + audit records."""
    previous = student.academic_status
    student.academic_status = new_status
    student.save(update_fields=["academic_status", "updated_at"])

    entry = StudentStatusHistory.objects.create(
        student=student,
        previous_status=previous,
        new_status=new_status,
        semester=semester,
        reason=reason.strip(),
        changed_by=request.user if request and request.user.is_authenticated else None,
    )

    log_audit_event(
        action="students.status_changed",
        user=request.user if request and request.user.is_authenticated else None,
        request=request,
        entity_type="Student",
        entity_id=student.pk,
        description=f"Status changed for {student.student_id_number}: {previous} -> {new_status}.",
        old_values={"academic_status": previous},
        new_values={"academic_status": new_status, "reason": reason.strip()},
    )
    return entry
