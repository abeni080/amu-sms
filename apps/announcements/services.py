"""Announcement targeting and bulk in-app notification dispatch services."""
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.registration.models import CourseRegistration
from apps.students.models import Student

from .models import Announcement, Notification


def notify_user(
    *,
    user: User,
    title: str,
    message: str,
    category: str = Notification.Category.GENERAL,
    reference_type: str = "",
    reference_id: object = "",
    link_url: str = "",
) -> Notification:
    return Notification.objects.create(
        user=user,
        title=title[:180],
        message=message,
        category=category,
        reference_type=reference_type,
        reference_id=str(reference_id) if reference_id not in (None, "") else "",
        link_url=link_url[:255],
    )


def resolve_announcement_recipients(announcement: Announcement):
    """Return active User queryset targeted by announcement scope."""
    scope = announcement.target_scope
    val = (announcement.target_value or "").strip()

    if scope == Announcement.TargetScope.ALL:
        return User.objects.filter(is_active=True)
    if scope == Announcement.TargetScope.ROLE and val:
        return User.objects.filter(is_active=True, user_roles__role__code=val).distinct()
    if scope == Announcement.TargetScope.COLLEGE and val.isdigit():
        return User.objects.filter(
            is_active=True, student_profile__department__college_id=int(val)
        ).distinct()
    if scope == Announcement.TargetScope.DEPARTMENT and val.isdigit():
        return User.objects.filter(
            is_active=True,
        ).filter(
            Q(student_profile__department_id=int(val))
            | Q(instructor_profile__department_id=int(val))
        ).distinct()
    if scope == Announcement.TargetScope.PROGRAM and val.isdigit():
        return User.objects.filter(
            is_active=True, student_profile__program_id=int(val)
        ).distinct()
    if scope == Announcement.TargetScope.COURSE_OFFERING and val.isdigit():
        user_ids = CourseRegistration.objects.filter(
            course_offering_id=int(val),
            status__in=[CourseRegistration.Status.APPROVED, CourseRegistration.Status.COMPLETED],
        ).values_list("student__user_id", flat=True)
        return User.objects.filter(is_active=True, pk__in=user_ids).distinct()
    return User.objects.none()


def dispatch_announcement_notifications(announcement: Announcement) -> int:
    recipients = list(resolve_announcement_recipients(announcement))
    if not recipients:
        return 0
    link = reverse("announcements:list")
    objs = [
        Notification(
            user=u,
            title=announcement.title[:180],
            message=announcement.content[:300],
            category=Notification.Category.ANNOUNCEMENT,
            reference_type="Announcement",
            reference_id=str(announcement.pk),
            link_url=link,
        )
        for u in recipients
    ]
    Notification.objects.bulk_create(objs)
    return len(objs)


def get_visible_announcements_for_user(user: User):
    now = timezone.now()
    base = Announcement.objects.filter(status=Announcement.Status.PUBLISHED).filter(
        Q(expires_at__isnull=True) | Q(expires_at__gt=now)
    ).select_related("author")

    if user.is_superuser or user.has_perm_code("announcements.publish"):
        return base

    q = Q(target_scope=Announcement.TargetScope.ALL)
    role_codes = user.get_role_codes()
    if role_codes:
        q |= Q(target_scope=Announcement.TargetScope.ROLE, target_value__in=role_codes)

    student = Student.objects.filter(user=user).select_related("department").first()
    if student:
        q |= Q(target_scope=Announcement.TargetScope.DEPARTMENT, target_value=str(student.department_id))
        q |= Q(target_scope=Announcement.TargetScope.COLLEGE, target_value=str(student.department.college_id))
        q |= Q(target_scope=Announcement.TargetScope.PROGRAM, target_value=str(student.program_id))
        off_ids = [
            str(oid)
            for oid in CourseRegistration.objects.filter(
                student=student,
                status__in=[CourseRegistration.Status.APPROVED, CourseRegistration.Status.COMPLETED],
            ).values_list("course_offering_id", flat=True)
        ]
        if off_ids:
            q |= Q(target_scope=Announcement.TargetScope.COURSE_OFFERING, target_value__in=off_ids)

    return base.filter(q).distinct()
